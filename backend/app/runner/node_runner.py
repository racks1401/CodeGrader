from pathlib import Path
import shutil

from app.config import settings
from app.runner.base import CompileResult, LanguageRunner, require_binary


class NodeRunner(LanguageRunner):
    language_id = "node"
    label = "JavaScript"
    limits_address_space = False  # V8 reserves far more address space than it uses

    def is_available(self) -> bool:
        return bool(shutil.which("node"))

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        node = require_binary("node", "Node.js")
        script_path = workdir / "solution.js"
        script_path.write_text(source_code, encoding="utf-8")
        return self._compile([node, "--check", str(script_path)], workdir, compile_timeout_ms, script_path)

    def command(self, workdir: Path, compile_result: CompileResult) -> list[str]:
        node = require_binary("node", "Node.js")
        script_path = compile_result.entrypoint_path or (workdir / "solution.js")
        return [node, f"--max-old-space-size={settings.max_memory_mb}", str(script_path)]
