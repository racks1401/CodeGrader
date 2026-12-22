from pathlib import Path

import pytest

from app.runner.registry import get_runner

CPP_SUM = "#include <iostream>\nint main() { int a, b; std::cin >> a >> b; std::cout << a + b; }\n"
C_SUM = '#include <stdio.h>\nint main(void) { int a, b; scanf("%d %d", &a, &b); printf("%d", a + b); return 0; }\n'


@pytest.mark.parametrize("language, source", [("cpp", CPP_SUM), ("c", C_SUM)])
def test_native_languages_run_and_report_compile_errors(tmp_path: Path, language, source):
    runner = get_runner(language)
    if not runner.is_available():
        pytest.skip(f"no {language} compiler here")
    compiled = runner.prepare(tmp_path, source, 20000)
    assert compiled.success, compiled.error_excerpt
    assert runner.run_case(tmp_path, compiled, "4 6\n", 3000).stdout == "10"

    broken = runner.prepare(tmp_path, "int main() { return oops; }", 20000)
    assert not broken.success
    assert "oops" in broken.error_excerpt
    assert str(tmp_path) not in broken.error_excerpt
