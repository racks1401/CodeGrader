from pathlib import Path
import sys
import tempfile

from app.config import settings
from app.runner.base import (
    CompileResult,
    LanguageRunner,
    RunResult,
    build_stripped_env,
    execute_subprocess,
)


class PythonRunner(LanguageRunner):
    language_id = "python"

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        script_path = workdir / "solution.py"
        script_path.write_text(source_code, encoding="utf-8")
        return CompileResult(success=True, entrypoint_path=script_path)

    def run_case(
        self,
        workdir: Path,
        compile_result: CompileResult,
        stdin_text: str,
        time_limit_ms: int,
        max_output_bytes: int | None = None,
    ) -> RunResult:
        script_path = compile_result.entrypoint_path or (workdir / "solution.py")
        return execute_subprocess(
            cmd=[sys.executable, str(script_path)],
            workdir=workdir,
            stdin_text=stdin_text,
            timeout_ms=time_limit_ms,
            max_output_bytes=max_output_bytes,
            max_memory_mb=settings.max_memory_mb,
        )


def run_python_code(
    source_code: str,
    stdin_text: str,
    time_limit_ms: int | None = None,
    max_output_bytes: int | None = None,
) -> RunResult:
    runner = PythonRunner()
    temp_dir = tempfile.TemporaryDirectory(prefix="codegrader_")
    try:
        workdir = Path(temp_dir.name)
        compiled = runner.prepare(workdir, source_code, settings.compile_timeout_ms)
        return runner.run_case(
            workdir=workdir,
            compile_result=compiled,
            stdin_text=stdin_text,
            time_limit_ms=time_limit_ms or settings.default_time_limit_ms,
            max_output_bytes=max_output_bytes,
        )
    finally:
        try:
            temp_dir.cleanup()
        except Exception:
            pass


__all__ = ["PythonRunner", "RunResult", "build_stripped_env", "run_python_code"]
