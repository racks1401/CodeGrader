import os
import tempfile

from app.runner.python_runner import build_stripped_env, run_python_code
from app.services.grading import normalize_output


def test_python_runner_pass_and_output_normalization():
    code = "name = input().strip()\nprint(f'Hello, {name}!   ')\n"
    res = run_python_code(code, "Alice\r\n", time_limit_ms=2000)
    assert res.status == "ok"
    assert normalize_output(res.stdout) == "Hello, Alice!"
    assert res.duration_ms >= 1


def test_python_runner_runtime_and_syntax_error():
    syntax_bad = "def broken(:\n    pass\n"
    res = run_python_code(syntax_bad, "", time_limit_ms=2000)
    assert res.status == "runtime_error"
    assert "SyntaxError" in res.stderr

    runtime_bad = "print(1 / 0)\n"
    res2 = run_python_code(runtime_bad, "", time_limit_ms=2000)
    assert res2.status == "runtime_error"
    assert "ZeroDivisionError" in res2.stderr


def test_python_runner_infinite_loop_timeout():
    infinite = "while True:\n    pass\n"
    res = run_python_code(infinite, "", time_limit_ms=300)
    assert res.status == "timeout"
    assert res.duration_ms >= 250


def test_python_runner_output_truncation():
    noisy = "print('A' * 200000)\n"
    res = run_python_code(noisy, "", time_limit_ms=2000, max_output_bytes=4096)
    assert res.status == "ok"
    assert res.output_truncated is True
    assert len(res.stdout.encode("utf-8")) <= 4096


def test_stripped_env_excludes_secrets(monkeypatch):
    monkeypatch.setenv("CODEGRADER_JWT_SECRET", "super-secret-value")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-secret")
    env = build_stripped_env()
    assert "CODEGRADER_JWT_SECRET" not in env
    assert "AWS_SECRET_ACCESS_KEY" not in env


def test_temp_dir_cleanup():
    before = set(os.listdir(tempfile.gettempdir()))
    run_python_code("print('clean')", "", time_limit_ms=1000)
    after = set(os.listdir(tempfile.gettempdir()))
    leaked = [name for name in (after - before) if name.startswith("codegrader_")]
    assert leaked == []
