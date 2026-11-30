from pathlib import Path
import shutil

from app.config import settings
from app.runner.base import CompileResult, LanguageRunner, RunResult, execute_subprocess


class JavaRunner(LanguageRunner):
    language_id = "java"

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        javac_bin = shutil.which("javac")
        if not javac_bin:
            return CompileResult(success=False, error_excerpt="javac compiler is not installed on host")

        source_path = workdir / "Main.java"
        source_path.write_text(source_code, encoding="utf-8")

        comp = execute_subprocess(
            cmd=[javac_bin, "-encoding", "UTF-8", str(source_path)],
            workdir=workdir,
            stdin_text="",
            timeout_ms=compile_timeout_ms,
            apply_memory_rlimit=False,  # JVM compiler uses virtual memory reservations
        )
        if comp.status == "timeout":
            return CompileResult(
                success=False,
                error_excerpt=f"Compilation timed out after {compile_timeout_ms} ms",
                duration_ms=comp.duration_ms,
            )
        if comp.status != "ok":
            err_msg = (comp.stderr or comp.stdout or "Compilation failed").strip()
            return CompileResult(
                success=False,
                error_excerpt=err_msg[:4000],
                duration_ms=comp.duration_ms,
            )
        return CompileResult(success=True, duration_ms=comp.duration_ms, entrypoint_path=workdir)

    def run_case(
        self,
        workdir: Path,
        compile_result: CompileResult,
        stdin_text: str,
        time_limit_ms: int,
        max_output_bytes: int | None = None,
    ) -> RunResult:
        java_bin = shutil.which("java")
        if not java_bin:
            return RunResult(
                status="runtime_error",
                stdout="",
                stderr="java runtime is not installed on host",
                duration_ms=0,
            )
        heap_mb = min(settings.max_memory_mb, 256)
        return execute_subprocess(
            cmd=[java_bin, f"-Xmx{heap_mb}m", "-cp", str(workdir), "Main"],
            workdir=workdir,
            stdin_text=stdin_text,
            timeout_ms=time_limit_ms,
            max_output_bytes=max_output_bytes,
            apply_memory_rlimit=False,  # JVM manages heap via -Xmx
        )
