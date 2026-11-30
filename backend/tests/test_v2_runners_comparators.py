from pathlib import Path
import tempfile

from app.runner.registry import canonical_language, get_runner
from app.services.comparators import compare_outputs


def _run_one(language: str, source: str, stdin_text: str = "", timeout_ms: int = 3000):
    runner = get_runner(language)
    with tempfile.TemporaryDirectory(prefix="cg_test_") as tmp:
        workdir = Path(tmp)
        comp = runner.prepare(workdir, source, compile_timeout_ms=10000)
        if not comp.success:
            return comp, None
        res = runner.run_case(workdir, comp, stdin_text, time_limit_ms=timeout_ms)
        return comp, res


def test_python_java_node_real_execution():
    py_code = "print(sum(map(int, input().split())))"
    comp, res = _run_one("python", py_code, "4 6\n")
    assert comp.success and res is not None
    assert res.status == "ok" and res.stdout.strip() == "10"

    js_code = (
        "const fs = require('fs');\n"
        "const nums = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\n"
        "console.log(nums[0] + nums[1]);\n"
    )
    comp, res = _run_one("node", js_code, "4 6\n")
    assert comp.success and res is not None
    assert res.status == "ok" and res.stdout.strip() == "10"

    java_code = (
        "import java.util.*;\n"
        "public class Main {\n"
        "  public static void main(String[] args) {\n"
        "    Scanner sc = new Scanner(System.in);\n"
        "    System.out.println(sc.nextInt() + sc.nextInt());\n"
        "  }\n"
        "}\n"
    )
    comp, res = _run_one("java", java_code, "4 6\n", timeout_ms=5000)
    assert comp.success and res is not None
    assert res.status == "ok" and res.stdout.strip() == "10"


def test_java_and_node_compile_errors_and_timeouts():
    bad_java = "public class Main { public static void main(String[] a) { int x = ; } }"
    comp, res = _run_one("java", bad_java)
    assert not comp.success and res is None
    assert comp.error_excerpt != ""

    bad_js = "function f( { return 1; }"
    comp, res = _run_one("node", bad_js)
    assert not comp.success and res is None

    inf_js = "while (true) {}"
    comp, res = _run_one("node", inf_js, timeout_ms=300)
    assert comp.success and res is not None and res.status == "timeout"

    inf_java = "public class Main { public static void main(String[] a) { while (true) {} } }"
    comp, res = _run_one("java", inf_java, timeout_ms=400)
    assert comp.success and res is not None and res.status == "timeout"


def test_language_canonicalization():
    assert canonical_language("python3") == "python"
    assert canonical_language("JavaScript") == "node"
    assert canonical_language("JAVA") == "java"


def test_output_comparators():
    # exact
    assert compare_outputs("a  \n", "a  \n", "exact") is True
    assert compare_outputs("a \n", "a\n", "exact") is False

    # whitespace_normalized
    assert compare_outputs("hello   \r\nworld  \n\n", "hello\nworld", "whitespace_normalized") is True

    # unordered_lines
    assert compare_outputs("b\na\nc\n", "c\na\nb", "unordered_lines") is True
    assert compare_outputs("a\na\nb", "a\nb\nb", "unordered_lines") is False

    # float_tolerance
    assert compare_outputs("3.1415926", "3.1415920", "float_tolerance", 1e-5) is True
    assert compare_outputs("3.14", "3.15", "float_tolerance", 1e-5) is False
    assert compare_outputs("val 1.0000001", "val 1.0000000", "float_tolerance", 1e-6) is True
    assert compare_outputs("val 1.0", "other 1.0", "float_tolerance", 1e-6) is False
    assert compare_outputs("nan", "nan", "float_tolerance", 1e-6) is False
    assert compare_outputs("inf -inf", "Infinity -Infinity", "float_tolerance", 1e-6) is True
    assert compare_outputs("inf", "-inf", "float_tolerance", 1e-6) is False
    assert compare_outputs("1.0 2.0", "1.0", "float_tolerance", 1e-6) is False
