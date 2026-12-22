import os
from pathlib import Path
import shutil

from app.runner.base import CompileResult, LanguageRunner, require_binary


class NativeRunner(LanguageRunner):
    def __init__(self, language_id: str, label: str, compiler: str, suffix: str, standard: str):
        self.language_id = language_id
        self.label = label
        self.compiler = compiler
        self.suffix = suffix
        self.standard = standard

    def is_available(self) -> bool:
        return bool(shutil.which(self.compiler))

    def prepare(self, workdir: Path, source_code: str, compile_timeout_ms: int) -> CompileResult:
        compiler = require_binary(self.compiler, f"The {self.label} compiler")
        source_path = workdir / f"solution{self.suffix}"
        source_path.write_text(source_code, encoding="utf-8")
        binary = self._binary(workdir)
        cmd = [compiler, f"-std={self.standard}", "-O2", "-static", "-o", str(binary), str(source_path), "-lm"]
        return self._compile(cmd, workdir, compile_timeout_ms, binary)

    def command(self, workdir: Path, compile_result: CompileResult) -> list[str]:
        return [str(compile_result.entrypoint_path or self._binary(workdir))]

    @staticmethod
    def _binary(workdir: Path) -> Path:
        return workdir / ("solution.exe" if os.name == "nt" else "solution")
