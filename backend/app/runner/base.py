from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from app.config import settings

try:
    import resource  # type: ignore[attr-defined]
except ImportError:  # Windows
    resource = None  # type: ignore[assignment]

if os.name == "nt":
    from app.runner.windows_job import CREATE_SUSPENDED, WindowsJob

MAX_STDERR_CHARS = 4000
MAX_FILE_BYTES = 16 * 1024 * 1024


class RunnerUnavailableError(Exception):
    pass


@dataclass
class CompileResult:
    success: bool
    error_excerpt: str = ""
    duration_ms: int = 0
    entrypoint_path: Path | None = None


@dataclass
class RunResult:
    status: str  # ok | runtime_error | timeout
    stdout: str
    stderr: str
    duration_ms: int
    returncode: int | None = None
    output_truncated: bool = False
    peak_memory_kb: int = 0
    stdout_truncated: bool = False


@dataclass
class _Capture:
    cap: int
    data: bytearray = field(default_factory=bytearray)
    truncated: bool = False

    def drain(self, stream) -> None:
        try:
            while chunk := stream.read1(65536):
                room = self.cap - len(self.data)
                if room > 0:
                    self.data += chunk[:room]
                if len(chunk) > room:
                    self.truncated = True
        except (OSError, ValueError):
            pass

    def text(self) -> str:
        return bytes(self.data).decode("utf-8", errors="replace")


def build_stripped_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return a minimal environment without host secrets."""
    env: dict[str, str] = {
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
    }
    for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "JAVA_HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    if extra:
        env.update(extra)
    return env


def require_binary(name: str, label: str) -> str:
    path = shutil.which(name)
    if not path:
        raise RunnerUnavailableError(f"{label} is not installed on the grading server")
    return path


def _make_posix_rlimit_fn(cpu_seconds: int, max_memory_mb: int | None):
    def _apply_limits() -> None:
        limits = [
            (resource.RLIMIT_CPU, cpu_seconds, cpu_seconds + 1),
            (resource.RLIMIT_FSIZE, MAX_FILE_BYTES, MAX_FILE_BYTES),
            (resource.RLIMIT_CORE, 0, 0),
        ]
        if max_memory_mb:
            mem_bytes = max_memory_mb * 1024 * 1024
            limits.append((resource.RLIMIT_AS, mem_bytes, mem_bytes))
        if settings.sandbox_user:
            limits.append((resource.RLIMIT_NPROC, 512, 512))
        for kind, soft, hard in limits:
            try:
                resource.setrlimit(kind, (soft, hard))
            except (ValueError, OSError):
                pass

    return _apply_limits


def give_to_sandbox_user(path: Path) -> None:
    if settings.sandbox_user and os.name == "posix":
        shutil.chown(path, user=settings.sandbox_user)


def lock_for_sandbox_user(workdir: Path) -> None:
    """After compiling, let student code read the work folder but not change it between tests."""
    if settings.sandbox_user and os.name == "posix":
        for path in (workdir, *workdir.iterdir()):
            os.chown(path, os.getuid(), os.getgid(), follow_symlinks=False)
        workdir.chmod(0o755)


def _feed_stdin(proc: subprocess.Popen, payload: bytes) -> None:
    try:
        proc.stdin.write(payload)
    except (OSError, ValueError):
        pass
    finally:
        try:
            proc.stdin.close()
        except (OSError, ValueError):
            pass


def _read_peak_kb(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/status", encoding="ascii", errors="replace") as status:
            return next((int(line.split()[1]) for line in status if line.startswith("VmHWM:")), 0)
    except (OSError, ValueError):
        return 0


def _wait_posix(proc: subprocess.Popen, deadline: float) -> tuple[bool, int]:
    timed_out = False
    server_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    sampled_peak = 0
    while True:
        sampled_peak = max(sampled_peak, _read_peak_kb(proc.pid))
        pid, wait_status, usage = os.wait4(proc.pid, os.WNOHANG)
        if pid:
            proc.returncode = os.waitstatus_to_exitcode(wait_status)
            # Linux starts ru_maxrss at the server's own peak, so it only counts once it is higher.
            exact = usage.ru_maxrss > server_peak
            return timed_out, int(usage.ru_maxrss) if exact else sampled_peak
        if not timed_out and time.perf_counter() >= deadline:
            timed_out = True
            _kill_group(proc.pid)
        time.sleep(0.003)


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def _wait_windows(proc: subprocess.Popen, job: "WindowsJob", timeout_s: float) -> tuple[bool, int]:
    timed_out = False
    try:
        proc.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
    peak_kb = job.peak_memory_kb()
    job.terminate()
    if not job.attached:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=5)
    proc.wait(timeout=5)
    return timed_out, peak_kb


def execute_subprocess(
    cmd: list[str],
    workdir: Path,
    stdin_text: str,
    timeout_ms: int,
    max_output_bytes: int | None = None,
    max_memory_mb: int | None = None,
    env_extra: dict[str, str] | None = None,
    apply_memory_rlimit: bool = True,
    cwd: Path | None = None,
) -> RunResult:
    timeout_s = max(0.1, timeout_ms / 1000.0)
    cap_bytes = max_output_bytes or settings.max_output_bytes
    mem_mb = (max_memory_mb or settings.max_memory_mb) if apply_memory_rlimit else None
    run_dir = str(cwd or workdir)

    env = build_stripped_env({"TEMP": run_dir, "TMP": run_dir, "TMPDIR": run_dir, "HOME": run_dir})
    env.update(env_extra or {})
    popen_kwargs: dict = {
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "cwd": run_dir,
        "env": env,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | CREATE_SUSPENDED
    else:
        popen_kwargs["start_new_session"] = True
        popen_kwargs["preexec_fn"] = _make_posix_rlimit_fn(math.ceil(timeout_s) + 1, mem_mb)
        if settings.sandbox_user:
            popen_kwargs["user"] = settings.sandbox_user
            popen_kwargs["extra_groups"] = []

    start = time.perf_counter()
    proc = subprocess.Popen(cmd, **popen_kwargs)
    job = WindowsJob(int(proc._handle), mem_mb) if os.name == "nt" else None

    out, err = _Capture(cap_bytes), _Capture(cap_bytes)
    threads = [
        threading.Thread(target=out.drain, args=(proc.stdout,), daemon=True),
        threading.Thread(target=err.drain, args=(proc.stderr,), daemon=True),
        threading.Thread(target=_feed_stdin, args=(proc, stdin_text.encode("utf-8", "replace")), daemon=True),
    ]
    for thread in threads:
        thread.start()

    try:
        if job:
            timed_out, peak_kb = _wait_windows(proc, job, timeout_s)
        else:
            timed_out, peak_kb = _wait_posix(proc, start + timeout_s)
            _kill_group(proc.pid)
    finally:
        if job:
            job.close()
    elapsed_ms = max(int((time.perf_counter() - start) * 1000), 1)

    for thread in threads:
        thread.join(timeout=2)
    if not any(thread.is_alive() for thread in threads):
        proc.stdout.close()
        proc.stderr.close()

    if os.name == "posix" and proc.returncode == -signal.SIGXCPU:
        timed_out = True
    stderr = _hide_paths(err.text(), workdir)
    if timed_out:
        status = "timeout"
        stderr = stderr or f"Execution timed out after {timeout_ms} ms"
    else:
        status = "ok" if proc.returncode == 0 else "runtime_error"
        if status == "runtime_error" and not stderr.strip():
            stderr = f"Process exited with code {proc.returncode}"

    return RunResult(
        status=status,
        stdout=out.text(),
        stderr=stderr[:MAX_STDERR_CHARS],
        duration_ms=elapsed_ms,
        returncode=None if timed_out else proc.returncode,
        output_truncated=out.truncated or err.truncated,
        stdout_truncated=out.truncated,
        peak_memory_kb=peak_kb,
    )


def _hide_paths(text: str, workdir: Path) -> str:
    for root in {str(workdir), os.path.realpath(workdir)}:
        for variant in (root, root.replace("\\", "/")):
            text = text.replace(variant + os.sep, "").replace(variant + "/", "").replace(variant, ".")
    return text


class LanguageRunner(ABC):
    language_id: str
    label: str

    @abstractmethod
    def is_available(self) -> bool:
        """Tell whether the toolchain exists on this host."""

    @abstractmethod
    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        """Write and optionally compile source code inside workdir."""

    @abstractmethod
    def command(self, workdir: Path, compile_result: CompileResult) -> list[str]:
        """Return the command that runs the prepared program."""

    limits_address_space = True

    def run_case(
        self,
        workdir: Path,
        compile_result: CompileResult,
        stdin_text: str,
        time_limit_ms: int,
        max_output_bytes: int | None = None,
    ) -> RunResult:
        # Every case gets an empty directory, so files written in one test cannot reach the next.
        case_dir = Path(tempfile.mkdtemp(prefix="case_", dir=workdir))
        give_to_sandbox_user(case_dir)
        try:
            return execute_subprocess(
                cmd=self.command(workdir, compile_result),
                workdir=workdir,
                cwd=case_dir,
                stdin_text=stdin_text,
                timeout_ms=time_limit_ms,
                max_output_bytes=max_output_bytes,
                apply_memory_rlimit=self.limits_address_space,
            )
        finally:
            shutil.rmtree(case_dir, ignore_errors=True)

    def _compile(self, cmd: list[str], workdir: Path, timeout_ms: int, entrypoint: Path) -> CompileResult:
        give_to_sandbox_user(workdir)
        result = execute_subprocess(
            cmd=cmd,
            workdir=workdir,
            stdin_text="",
            timeout_ms=timeout_ms,
            apply_memory_rlimit=False,
        )
        lock_for_sandbox_user(workdir)
        if result.status == "ok":
            return CompileResult(success=True, duration_ms=result.duration_ms, entrypoint_path=entrypoint)
        if result.status == "timeout":
            message = f"Compilation timed out after {timeout_ms} ms"
        else:
            message = (result.stderr or result.stdout or "Compilation failed").strip()
        return CompileResult(success=False, error_excerpt=message, duration_ms=result.duration_ms)
