from dataclasses import dataclass
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from app.config import settings


@dataclass
class RunResult:
    status: str  # ok | runtime_error | timeout
    stdout: str
    stderr: str
    duration_ms: int
    returncode: int | None = None
    output_truncated: bool = False


def build_stripped_env() -> dict[str, str]:
    """Return a minimal environment without host secrets."""
    env: dict[str, str] = {
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def _decode_and_cap(data: bytes | str | None, max_bytes: int) -> tuple[str, bool]:
    if data is None:
        return "", False
    if isinstance(data, str):
        raw = data.encode("utf-8", errors="replace")
    else:
        raw = data
    truncated = len(raw) > max_bytes
    if truncated:
        raw = raw[:max_bytes]
    return raw.decode("utf-8", errors="replace"), truncated


def _kill_process_tree(proc: subprocess.Popen) -> None:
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


def run_python_code(
    source_code: str,
    stdin_text: str,
    time_limit_ms: int | None = None,
    max_output_bytes: int | None = None,
) -> RunResult:
    timeout_s = (time_limit_ms or settings.default_time_limit_ms) / 1000.0
    cap_bytes = max_output_bytes or settings.max_output_bytes

    temp_dir = tempfile.TemporaryDirectory(prefix="codegrader_")
    try:
        workdir = Path(temp_dir.name)
        script_path = workdir / "solution.py"
        script_path.write_text(source_code, encoding="utf-8")

        popen_kwargs: dict = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "cwd": str(workdir),
            "env": build_stripped_env(),
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            popen_kwargs["start_new_session"] = True

        start = time.perf_counter()
        proc = subprocess.Popen([sys.executable, str(script_path)], **popen_kwargs)
        try:
            stdout_bytes, stderr_bytes = proc.communicate(
                input=stdin_text.encode("utf-8"),
                timeout=timeout_s,
            )
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            stdout_str, out_trunc = _decode_and_cap(stdout_bytes, cap_bytes)
            stderr_str, err_trunc = _decode_and_cap(stderr_bytes, cap_bytes)
            status = "ok" if proc.returncode == 0 else "runtime_error"
            return RunResult(
                status=status,
                stdout=stdout_str,
                stderr=stderr_str[:4000],
                duration_ms=max(elapsed_ms, 1),
                returncode=proc.returncode,
                output_truncated=out_trunc or err_trunc,
            )
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc)
            try:
                stdout_bytes, stderr_bytes = proc.communicate(timeout=2)
            except Exception:
                stdout_bytes, stderr_bytes = b"", b""
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            stdout_str, out_trunc = _decode_and_cap(stdout_bytes, cap_bytes)
            stderr_str, err_trunc = _decode_and_cap(stderr_bytes, cap_bytes)
            return RunResult(
                status="timeout",
                stdout=stdout_str,
                stderr=(stderr_str or f"Execution timed out after {int(timeout_s * 1000)} ms")[:4000],
                duration_ms=elapsed_ms,
                returncode=None,
                output_truncated=out_trunc or err_trunc,
            )
    finally:
        try:
            temp_dir.cleanup()
        except Exception:
            pass
