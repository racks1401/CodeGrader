from datetime import datetime, timedelta, timezone
import io
import json
import zipfile

import pytest

from app.services.comparators import compare_outputs

ECHO = "print(input())"


def make_assignment(client, headers, **overrides):
    body = {
        "title": "Echo",
        "description": "Print the input",
        "allowed_languages": ["python"],
        "test_cases": [
            {"name": "One", "stdin_text": "a\n", "expected_stdout": "a", "points": 30},
            {"name": "Two", "stdin_text": "b\n", "expected_stdout": "b", "is_hidden": True, "points": 20},
        ],
        **overrides,
    }
    resp = client.post("/api/courses/1/assignments", json=body, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def submit(client, headers, assignment_id, code=ECHO, language="python"):
    return client.post(
        f"/api/assignments/{assignment_id}/submissions",
        json={"language": language, "source_code": code},
        headers=headers,
    )


def zip_of(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


def upload(client, headers, assignment_id, data: bytes, replace="false"):
    return client.post(
        f"/api/assignments/{assignment_id}/test-cases/upload-zip",
        files={"file": ("tests.zip", data, "application/zip")},
        data={"replace": replace},
        headers=headers,
    )


def test_times_keep_their_utc_offset(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher, due_at="2030-01-01T10:00:00+05:30")
    due = client.get(f"/api/assignments/{a['id']}", headers=teacher).json()["due_at"]
    assert datetime.fromisoformat(due) == datetime(2030, 1, 1, 4, 30, tzinfo=timezone.utc)


def test_dates_and_attempt_limit_can_be_cleared(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher, due_at="2030-01-01T10:00:00Z", max_attempts=3)
    cleared = client.patch(
        f"/api/assignments/{a['id']}", json={"due_at": None, "max_attempts": None}, headers=teacher
    ).json()
    assert cleared["due_at"] is None
    assert cleared["max_attempts"] is None
    assert cleared["title"] == "Echo"


@pytest.mark.parametrize(
    "bad",
    [
        {"allowed_languages": ["ruby"]},
        {"allowed_languages": []},
        {"starter_code": {"ruby": "x"}},
        {"title": "   "},
        {"due_at": "2030-01-02T00:00:00Z", "hard_cutoff_at": "2030-01-01T00:00:00Z"},
    ],
)
def test_bad_assignment_settings_are_refused(client, login, bad):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    assert client.patch(f"/api/assignments/{a['id']}", json=bad, headers=teacher).status_code in (400, 422)


def test_max_score_follows_test_points(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    assert a["max_score"] == 50
    added = client.post(
        f"/api/assignments/{a['id']}/test-cases", json={"name": "Three", "points": 10}, headers=teacher
    ).json()
    assert added["order_index"] == 2
    assert client.get(f"/api/assignments/{a['id']}", headers=teacher).json()["max_score"] == 60


def test_attempt_limit_ignores_compile_errors(client, login):
    alice = login("alice")
    a = make_assignment(client, login("instructor"), max_attempts=1)
    assert submit(client, alice, a["id"], "def (").json()["status"] == "compile_error"
    assert submit(client, alice, a["id"]).status_code == 201
    refused = submit(client, alice, a["id"])
    assert refused.status_code == 400
    assert "attempts" in refused.json()["detail"]


def test_closed_assignment_never_runs_the_code(client, login, monkeypatch):
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    a = make_assignment(client, login("instructor"), hard_cutoff_at=past.isoformat())
    monkeypatch.setattr("app.services.grading.grade_source", lambda *_: pytest.fail("code was executed"))
    assert submit(client, login("alice"), a["id"]).status_code == 400


def test_assignment_without_tests_refuses_submissions(client, login):
    a = make_assignment(client, login("instructor"), test_cases=[])
    assert submit(client, login("alice"), a["id"]).status_code == 400


def test_instructor_tests_solution_without_submitting(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    assert submit(client, teacher, a["id"]).status_code == 403
    dry = client.post(f"/api/assignments/{a['id']}/dry-run", json={"source_code": ECHO}, headers=teacher).json()
    assert [r["is_hidden"] for r in dry["results"]] == [False, True]
    assert dry["status"] == "passed"


def test_custom_input_run(client, login):
    alice = login("alice")
    ran = client.post(
        "/api/assignments/1/run", json={"source_code": "print(input()[::-1])", "stdin_text": "abc"}, headers=alice
    ).json()
    assert ran["status"] == "ok"
    assert ran["stdout"].strip() == "cba"


def test_missing_compiler_is_not_blamed_on_the_student(client, login, monkeypatch):
    monkeypatch.setattr("app.runner.base.shutil.which", lambda _name: None)
    resp = submit(client, login("alice"), 1, "class Main {}", "java")
    assert resp.status_code == 503


def test_files_do_not_carry_over_between_tests(client, login):
    a = make_assignment(client, login("instructor"))
    code = "import os\nprint(input() if not os.path.exists('seen') else 'leak')\nopen('seen', 'w').close()"
    assert submit(client, login("alice"), a["id"], code).json()["status"] == "passed"


def test_changed_tests_mark_submissions_stale_until_regrade(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    submit(client, login("alice"), a["id"])
    url = f"/api/assignments/{a['id']}"
    assert client.get(url, headers=teacher).json()["stale_submission_count"] == 0

    test_id = a["test_cases"][0]["id"]
    client.patch(f"/api/test-cases/{test_id}", json={"name": "Renamed"}, headers=teacher)
    assert client.get(url, headers=teacher).json()["stale_submission_count"] == 0
    client.patch(f"/api/test-cases/{test_id}", json={"expected_stdout": "z"}, headers=teacher)
    assert client.get(url, headers=teacher).json()["stale_submission_count"] == 1

    run = client.post(f"{url}/regrade", json={"reason": "Fixed test"}, headers=teacher).json()
    assert run["changed_count"] == 1
    assert run["diffs"][0]["new_raw_score"] == 20
    assert client.get(url, headers=teacher).json()["stale_submission_count"] == 0


def test_regrade_keeps_override(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    sub = submit(client, login("alice"), a["id"]).json()
    client.patch(
        f"/api/submissions/{sub['id']}/manual-grade",
        json={"override_score": 12, "override_reason": "Oral exam"},
        headers=teacher,
    )
    client.post(f"/api/assignments/{a['id']}/regrade", headers=teacher)
    assert client.get(f"/api/submissions/{sub['id']}", headers=teacher).json()["total_score"] == 12


def test_zip_without_manifest_pairs_files_by_name(client, login):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    data = zip_of({"10.in": "x", "10.out": "x", "2.in": "y", "2.out": "y", "hidden/3.in": "z", "hidden/3.out": "z"})
    created = upload(client, teacher, a["id"], data, replace="true").json()
    assert [(t["name"], t["is_hidden"]) for t in created] == [("Test 2", False), ("Test 10", False), ("Test 3", True)]
    assert len(client.get(f"/api/assignments/{a['id']}", headers=teacher).json()["test_cases"]) == 3


@pytest.mark.parametrize("field, value", [("points", "many"), ("points", -1), ("order_index", "first")])
def test_zip_with_bad_values_changes_nothing(client, login, field, value):
    teacher = login("instructor")
    a = make_assignment(client, teacher)
    entry = {"input_file": "1.in", "output_file": "1.out", field: value}
    data = zip_of({"1.in": "x", "1.out": "x", "manifest.json": json.dumps([entry])})
    assert upload(client, teacher, a["id"], data, replace="true").status_code == 400
    assert len(client.get(f"/api/assignments/{a['id']}", headers=teacher).json()["test_cases"]) == 2


def test_damaged_zip_is_refused(client, login):
    data = zip_of({"1.in": "x" * 50, "1.out": "x" * 50}).replace(b"x" * 50, b"y" * 50, 1)
    assert upload(client, login("instructor"), 1, data).status_code == 400


def test_exact_comparator_accepts_one_final_newline():
    assert compare_outputs("0 1\n", "0 1", "exact") is True
    assert compare_outputs("0 1\n\n", "0 1", "exact") is False
