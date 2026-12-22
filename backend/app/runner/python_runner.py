from pathlib import Path
import sys
import tempfile

from app.config import settings
from app.runner.base import (
    CompileResult,
    LanguageRunner,
    RunResult,
    build_stripped_env,
)

# The base interpreter keeps student code away from the packages in the server's venv.
_PYTHON = getattr(sys, "_base_executable", None) or sys.executable
_SYNTAX_CHECK = "import sys; compile(open(sys.argv[1], encoding='utf-8').read(), 'solution.py', 'exec')"


class PythonRunner(LanguageRunner):
    language_id = "python"
    label = "Python"

    def is_available(self) -> bool:
        return True

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        script_path = workdir / "solution.py"
        script_path.write_text(source_code, encoding="utf-8")
        checked = self._compile(
            [_PYTHON, "-s", "-c", _SYNTAX_CHECK, str(script_path)], workdir, compile_timeout_ms, script_path
        )
        if not checked.success:
            _, _, tail = checked.error_excerpt.partition('File "solution.py"')
            if tail:
                checked.error_excerpt = f'File "solution.py"{tail}'
        return checked

    def command(self, workdir: Path, compile_result: CompileResult) -> list[str]:
        return [_PYTHON, "-s", str(compile_result.entrypoint_path or (workdir / "solution.py"))]


def run_python_code(
    source_code: str,
    stdin_text: str,
    time_limit_ms: int | None = None,
    max_output_bytes: int | None = None,
) -> RunResult:
    runner = PythonRunner()
    with tempfile.TemporaryDirectory(prefix="codegrader_", ignore_cleanup_errors=True) as tmp:
        workdir = Path(tmp)
        compiled = runner.prepare(workdir, source_code, settings.compile_timeout_ms)
        return runner.run_case(
            workdir=workdir,
            compile_result=compiled,
            stdin_text=stdin_text,
            time_limit_ms=time_limit_ms or settings.default_time_limit_ms,
            max_output_bytes=max_output_bytes,
        )


__all__ = ["PythonRunner", "RunResult", "build_stripped_env", "run_python_code"]
