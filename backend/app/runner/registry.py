from app.runner.base import LanguageRunner
from app.runner.java_runner import JavaRunner
from app.runner.node_runner import NodeRunner
from app.runner.python_runner import PythonRunner

_RUNNERS: dict[str, LanguageRunner] = {
    "python": PythonRunner(),
    "python3": PythonRunner(),
    "java": JavaRunner(),
    "node": NodeRunner(),
    "javascript": NodeRunner(),
    "js": NodeRunner(),
}


def canonical_language(language: str) -> str:
    norm = language.strip().lower()
    if norm in ("python", "python3"):
        return "python"
    if norm in ("node", "javascript", "js"):
        return "node"
    if norm == "java":
        return "java"
    return norm


def get_runner(language: str) -> LanguageRunner:
    key = canonical_language(language)
    runner = _RUNNERS.get(key)
    if not runner:
        raise ValueError(f"Unsupported language: {language}")
    return runner
