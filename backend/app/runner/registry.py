from app.runner.base import LanguageRunner
from app.runner.java_runner import JavaRunner
from app.runner.native_runner import NativeRunner
from app.runner.node_runner import NodeRunner
from app.runner.python_runner import PythonRunner

RUNNERS: dict[str, LanguageRunner] = {
    runner.language_id: runner
    for runner in (
        PythonRunner(),
        NodeRunner(),
        JavaRunner(),
        NativeRunner("cpp", "C++", "g++", ".cpp", "c++17"),
        NativeRunner("c", "C", "gcc", ".c", "c11"),
    )
}

_ALIASES = {"python3": "python", "py": "python", "javascript": "node", "js": "node", "c++": "cpp"}


def canonical_language(language: str) -> str:
    norm = language.strip().lower()
    return _ALIASES.get(norm, norm)


def is_supported(language: str) -> bool:
    return canonical_language(language) in RUNNERS


def get_runner(language: str) -> LanguageRunner:
    runner = RUNNERS.get(canonical_language(language))
    if not runner:
        raise ValueError(f"Unsupported language: {language}")
    return runner
