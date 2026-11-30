def _auth_header(client, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_role_guards_return_403_for_students(client):
    student_headers = _auth_header(client, "alice@codegrader.edu", "student123")

    # Student cannot create course
    r1 = client.post(
        "/api/courses",
        json={"code": "CS999", "title": "Unauthorized"},
        headers=student_headers,
    )
    assert r1.status_code == 403

    # Student cannot access gradebook
    r2 = client.get("/api/courses/1/gradebook", headers=student_headers)
    assert r2.status_code == 403

    # Unauthenticated request returns 401
    r3 = client.get("/api/courses")
    assert r3.status_code == 401


def test_unenrolled_student_cannot_access_course_or_assignment(client):
    # Register a brand new student not enrolled in CS101
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Outsider",
            "email": "outsider@codegrader.edu",
            "password": "password123",
            "role": "student",
        },
    )
    assert reg.status_code == 201
    outsider_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    assert client.get("/api/courses/1", headers=outsider_headers).status_code == 403
    assert client.get("/api/assignments/1", headers=outsider_headers).status_code == 403


def test_hidden_test_masking_for_students_vs_instructors(client):
    student_headers = _auth_header(client, "alice@codegrader.edu", "student123")
    inst_headers = _auth_header(client, "instructor@codegrader.edu", "instructor123")

    # Assignment detail for student masks hidden test stdin/stdout
    a_student = client.get("/api/assignments/1", headers=student_headers).json()
    hidden_cases = [tc for tc in a_student["test_cases"] if tc["is_hidden"]]
    public_cases = [tc for tc in a_student["test_cases"] if not tc["is_hidden"]]
    assert len(hidden_cases) == 3
    assert len(public_cases) == 2
    for tc in hidden_cases:
        assert tc["stdin_text"] is None
        assert tc["expected_stdout"] is None
    for tc in public_cases:
        assert tc["stdin_text"] is not None
        assert tc["expected_stdout"] is not None

    # Instructor sees full hidden inputs and expected outputs
    a_inst = client.get("/api/assignments/1", headers=inst_headers).json()
    for tc in a_inst["test_cases"]:
        assert tc["stdin_text"] is not None
        assert tc["expected_stdout"] is not None

    # Student submission masks hidden test results too
    sub_resp = client.post(
        "/api/assignments/1/submissions",
        json={
            "language": "python",
            "source_code": (
                "import sys\n"
                "lines = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]\n"
                "t = int(lines[0])\n"
                "nums = list(map(int, lines[1].split()))\n"
                "seen = {}\n"
                "ans = '-1'\n"
                "for i, x in enumerate(nums):\n"
                "    if t - x in seen:\n"
                "        ans = f'{seen[t-x]} {i}'\n"
                "        break\n"
                "    seen[x] = i\n"
                "print(ans)\n"
            ),
        },
        headers=student_headers,
    )
    assert sub_resp.status_code == 201
    sub_data = sub_resp.json()
    assert sub_data["status"] == "passed"
    assert sub_data["total_score"] == 100.0
    for res in sub_data["results"]:
        if res["is_hidden"]:
            assert res["stdin_text"] is None
            assert res["expected_stdout"] is None
            assert res["actual_stdout"] is None
            assert res["stderr_excerpt"] == ""
        else:
            assert res["actual_stdout"] is not None

    # Instructor viewing the same submission sees hidden actual_stdout
    sub_inst = client.get(f"/api/submissions/{sub_data['id']}", headers=inst_headers).json()
    for res in sub_inst["results"]:
        assert res["actual_stdout"] is not None
        assert res["expected_stdout"] is not None


def test_student_cannot_view_other_students_submission(client):
    alice_headers = _auth_header(client, "alice@codegrader.edu", "student123")
    bob_headers = _auth_header(client, "bob@codegrader.edu", "student123")

    alice_subs = client.get("/api/assignments/1/submissions", headers=alice_headers).json()
    assert len(alice_subs) >= 1
    alice_sub_id = alice_subs[0]["id"]

    resp = client.get(f"/api/submissions/{alice_sub_id}", headers=bob_headers)
    assert resp.status_code == 403


def test_instructor_gradebook_shows_enrolled_students(client):
    inst_headers = _auth_header(client, "instructor@codegrader.edu", "instructor123")
    resp = client.get("/api/courses/1/gradebook", headers=inst_headers)
    assert resp.status_code == 200
    rows = resp.json()
    # 3 seeded students * 3 seeded assignments = 9 entries
    assert len(rows) == 9
