"""Grade one program per language in the running container and check that student code is confined."""
import json
import time
import urllib.request

BASE = "http://localhost:8000"
PROGRAMS = {
    "python": "print(sum(map(int, input().split())))",
    "node": "const [a, b] = require('fs').readFileSync(0, 'utf8').split(' ').map(Number); console.log(a + b)",
    "java": "import java.util.*; public class Main { public static void main(String[] x) {"
    " Scanner s = new Scanner(System.in); System.out.println(s.nextInt() + s.nextInt()); } }",
    "cpp": "#include <iostream>\nint main() { int a, b; std::cin >> a >> b; std::cout << a + b; }",
    "c": '#include <stdio.h>\nint main(void) { int a, b; scanf("%d %d", &a, &b); printf("%d", a + b); return 0; }',
}
PROBE = """
import os
print(os.getuid() != 0)
for path in ("/data/codegrader.db", "/data/jwt_secret", "../solution.py"):
    try:
        open(path, "a").close()
        print("opened", path)
    except PermissionError:
        print("denied")
"""


def call(path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(BASE + path, data, headers), timeout=60) as resp:
        return json.load(resp)


def sign_in(email, password):
    return call("/api/auth/login", {"email": email, "password": password})["access_token"]


for _ in range(60):
    try:
        call("/api/health")
        break
    except OSError:
        time.sleep(1)

teacher = sign_in("instructor@codegrader.edu", "instructor123")
assignment = call(
    "/api/courses/1/assignments",
    {
        "title": "Sum",
        "description": "Add two numbers",
        "allowed_languages": list(PROGRAMS),
        "time_limit_ms": 5000,
        "test_cases": [{"name": "Small", "stdin_text": "2 3", "expected_stdout": "5"}],
    },
    teacher,
)
student = sign_in("alice@codegrader.edu", "student123")
base = f"/api/assignments/{assignment['id']}"
for language, source in PROGRAMS.items():
    result = call(f"{base}/submissions", {"language": language, "source_code": source}, student)
    print(language, result["status"], result["compile_error_excerpt"])
    assert result["status"] == "passed", result

probe = call(f"{base}/run", {"language": "python", "source_code": PROBE}, student)
print(probe)
assert probe["stdout"].split() == ["True", "denied", "denied", "denied"]
