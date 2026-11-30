from abc import ABC, abstractmethod
from dataclasses import dataclass
import math
import os
from pathlib import Path
import signal
import subprocess
import time

from app.config import settings

try:
    import resource  # type: ignore[attr-defined]
except ImportError:  # Windows
    resource = None  # type: ignore[assignment]


@dataclass
class CompileResult:
    success: bool
    error_excerpt: str = ""
    duration_ms: int = 0
    entrypoint_path: Path | None = None


@dataclass
class RunResult:
    status: str  # ok | runtime_error | timeout | compile_error
    stdout: str
    stderr: str
    duration_ms: int
    returncode: int | None = None
    output_truncated: bool = False
    peak_memory_kb: int = 0


def build_stripped_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return a minimal environment without host secrets."""
    env: dict[str, str] = {
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "JAVA_HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    if extra:
        env.update(extra)
    return env


def decode_and_cap(data: bytes | str | None, max_bytes: int) -> tuple[str, bool]:
    if data is None:
        return "", False
    raw = data.encode("utf-8", errors="replace") if isinstance(data, str) else data
    truncated = len(raw) > max_bytes
    if truncated:
        raw = raw[:max_bytes]
    return raw.decode("utf-8", errors="replace"), truncated


def kill_process_tree(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                timeout=5,
            )
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _make_posix_rlimit_fn(cpu_seconds: int, max_memory_mb: int | None):
    if resource is None or os.name != "posix":
        return None

    def _apply_limits() -> None:
        os.setsid()
        cpu_limit = max(1, cpu_seconds)
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit + 1))
        if max_memory_mb and max_memory_mb > 0:
            mem_bytes = max_memory_mb * 1024 * 1024
            try:
                resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
            except (ValueError, OSError):
                pass

    return _apply_limits


def execute_subprocess(
    cmd: list[str],
    workdir: Path,
    stdin_text: str,
    timeout_ms: int,
    max_output_bytes: int | None = None,
    max_memory_mb: int | None = None,
    env_extra: dict[str, str] | None = None,
    apply_memory_rlimit: bool = True,
) -> RunResult:
    timeout_s = max(0.1, timeout_ms / 1000.0)
    cap_bytes = max_output_bytes or settings.max_output_bytes
    mem_mb = (max_memory_mb or settings.max_memory_mb) if apply_memory_rlimit else None

    popen_kwargs: dict = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "cwd": str(workdir),
        "env": build_stripped_env(env_extra),
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        cpu_secs = math.ceil(timeout_s) + 1
        popen_kwargs["preexec_fn"] = _make_posix_rlimit_fn(cpu_secs, mem_mb)

    rusage_before_kb = 0
    if resource is not None and os.name == "posix":
        rusage_before_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss

    start = time.perf_counter()
    proc = subprocess.Popen(cmd, **popen_kwargs)
    try:
        stdout_bytes, stderr_bytes = proc.communicate(
            input=stdin_text.encode("utf-8"),
            timeout=timeout_s,
        )
        elapsed_ms = max(int((time.perf_counter() - start) * 1000), 1)
        peak_kb = 0
        if resource is not None and os.name == "posix":
            after_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
            peak_kb = max(after_kb, rusage_before_kb)

        stdout_str, out_trunc = decode_and_cap(stdout_bytes, cap_bytes)
        stderr_str, err_trunc = decode_and_cap(stderr_bytes, cap_bytes)
        status = "ok" if proc.returncode == 0 else "runtime_error"
        return RunResult(
            status=status,
            stdout=stdout_str,
            stderr=stderr_str[:4000],
            duration_ms=elapsed_ms,
            returncode=proc.returncode,
            output_truncated=out_trunc or err_trunc,
            peak_memory_kb=peak_kb,
        )
    except subprocess.TimeoutExpired:
        kill_process_tree(proc)
        try:
            stdout_bytes, stderr_bytes = proc.communicate(timeout=2)
        except Exception:
            stdout_bytes, stderr_bytes = b"", b""
        elapsed_ms = max(int((time.perf_counter() - start) * 1000), 1)
        stdout_str, out_trunc = decode_and_cap(stdout_bytes, cap_bytes)
        stderr_str, err_trunc = decode_and_cap(stderr_bytes, cap_bytes)
        return RunResult(
            status="timeout",
            stdout=stdout_str,
            stderr=(stderr_str or f"Execution timed out after {timeout_ms} ms")[:4000],
            duration_ms=elapsed_ms,
            returncode=None,
            output_truncated=out_trunc or err_trunc,
            peak_memory_kb=0,
        )


class LanguageRunner(ABC):
    language_id: str

    @abstractmethod
    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        """Write and optionally compile source code inside workdir."""

    @abstractmethod
    def run_case(
        self,
        workdir: Path,
        compile_result: CompileResult,
        stdin_text: str,
        time_limit_ms: int,
        max_output_bytes: int | None = None,
    ) -> RunResult:
        """Execute one test case inside workdir."""
