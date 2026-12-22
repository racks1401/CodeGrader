import os
import tempfile
import time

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


def test_temp_dir_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    run_python_code("open('left.txt', 'w').write('x')", "", time_limit_ms=2000)
    assert os.listdir(tmp_path) == []


def test_flood_of_output_is_capped_while_running():
    res = run_python_code("while True: print('A' * 10000)", "", time_limit_ms=600)
    assert res.status == "timeout"
    assert res.stdout_truncated is True
    assert len(res.stdout) <= 65536


def test_background_child_does_not_block_or_survive(tmp_path):
    marker = tmp_path / "alive.txt"
    child = f"import time; time.sleep(1.2); open({str(marker)!r}, 'w').write('x')"
    code = (
        "import subprocess, sys\n"
        f"subprocess.Popen([sys.executable, '-c', {child!r}])\n"
        "print('done')\n"
    )
    started = time.perf_counter()
    res = run_python_code(code, "", time_limit_ms=3000)
    assert res.status == "ok"
    assert time.perf_counter() - started < 1.2
    time.sleep(1.5)
    assert not marker.exists()


def test_memory_limit_stops_large_allocation():
    res = run_python_code("x = bytearray(600 * 1024 * 1024)\nprint(len(x))", "", time_limit_ms=4000)
    assert res.status == "runtime_error"
    assert "MemoryError" in res.stderr


def test_peak_memory_is_measured_per_process():
    big = run_python_code("x = bytearray(80 * 1024 * 1024)", "", time_limit_ms=4000)
    small = run_python_code("print(1)", "", time_limit_ms=4000)
    assert big.peak_memory_kb > 80 * 1024
    assert 0 < small.peak_memory_kb < 60 * 1024


def test_error_text_hides_server_paths():
    res = run_python_code("raise ValueError('caf\u00e9')", "", time_limit_ms=2000)
    assert 'File "solution.py"' in res.stderr
    assert "caf\u00e9" in res.stderr
    assert tempfile.gettempdir() not in res.stderr
