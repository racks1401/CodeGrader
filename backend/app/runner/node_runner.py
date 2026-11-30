from pathlib import Path
import shutil

from app.config import settings
from app.runner.base import CompileResult, LanguageRunner, RunResult, execute_subprocess


class NodeRunner(LanguageRunner):
    language_id = "node"

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        node_bin = shutil.which("node")
        if not node_bin:
            return CompileResult(success=False, error_excerpt="node runtime is not installed on host")

        script_path = workdir / "solution.js"
        script_path.write_text(source_code, encoding="utf-8")

        # Syntax check via `node --check` so JS syntax errors classify cleanly as compile_error
        check = execute_subprocess(
            cmd=[node_bin, "--check", str(script_path)],
            workdir=workdir,
            stdin_text="",
            timeout_ms=compile_timeout_ms,
            apply_memory_rlimit=False,
        )
        if check.status != "ok":
            return CompileResult(
                success=False,
                error_excerpt=(check.stderr or check.stdout or "JavaScript syntax error")[:4000],
                duration_ms=check.duration_ms,
            )
        return CompileResult(success=True, duration_ms=check.duration_ms, entrypoint_path=script_path)

    def run_case(
        self,
        workdir: Path,
        compile_result: CompileResult,
        stdin_text: str,
        time_limit_ms: int,
        max_output_bytes: int | None = None,
    ) -> RunResult:
        node_bin = shutil.which("node")
        if not node_bin:
            return RunResult(
                status="runtime_error",
                stdout="",
                stderr="node runtime is not installed on host",
                duration_ms=0,
            )
        script_path = compile_result.entrypoint_path or (workdir / "solution.js")
        return execute_subprocess(
            cmd=[node_bin, f"--max-old-space-size={settings.max_memory_mb}", str(script_path)],
            workdir=workdir,
            stdin_text=stdin_text,
            timeout_ms=time_limit_ms,
            max_output_bytes=max_output_bytes,
            apply_memory_rlimit=False,  # V8 reserves large virtual address space
        )
