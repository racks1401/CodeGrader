from pathlib import Path
import shutil

from app.config import settings
from app.runner.base import CompileResult, LanguageRunner, require_binary


class JavaRunner(LanguageRunner):
    language_id = "java"
    label = "Java"
    limits_address_space = False  # the JVM reserves far more address space than it uses

    def is_available(self) -> bool:
        return bool(shutil.which("javac") and shutil.which("java"))

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        javac = require_binary("javac", "The Java compiler")
        source_path = workdir / "Main.java"
        source_path.write_text(source_code, encoding="utf-8")
        cmd = [javac, "-encoding", "UTF-8", "-d", str(workdir), str(source_path)]
        return self._compile(cmd, workdir, compile_timeout_ms, workdir)

    def command(self, workdir: Path, compile_result: CompileResult) -> list[str]:
        java = require_binary("java", "The Java runtime")
        return [java, f"-Xmx{settings.max_memory_mb}m", "-Dstdout.encoding=UTF-8", "-cp", str(workdir), "Main"]
