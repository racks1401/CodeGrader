from datetime import datetime, timedelta, timezone
import io
import json
import zipfile

from app.services.late_penalty import HardCutoffExceededError, compute_late_penalty


def _auth_header(client, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_late_penalty_engine_unit_and_cutoff():
    due = datetime(2026, 11, 10, 23, 59, tzinfo=timezone.utc)
    # Within 30-min grace period -> 0 penalty
    res_grace = compute_late_penalty(
        due_at=due,
        grace_minutes=30,
        late_penalty_per_day_pct=10.0,
        hard_cutoff_at=due + timedelta(days=3),
        submitted_at=due + timedelta(minutes=20),
        raw_score=80.0,
    )
    assert res_grace.is_late is False
    assert res_grace.late_days == 0
    assert res_grace.final_score == 80.0

    # 25 hours past grace -> 2 late days -> 20% penalty on 80 = 64.0
    res_late = compute_late_penalty(
        due_at=due,
        grace_minutes=30,
        late_penalty_per_day_pct=10.0,
        hard_cutoff_at=due + timedelta(days=3),
        submitted_at=due + timedelta(minutes=30, hours=25),
        raw_score=80.0,
    )
    assert res_late.is_late is True
    assert res_late.late_days == 2
    assert res_late.penalty_pct == 20.0
    assert res_late.final_score == 64.0

    # Past hard cutoff -> HardCutoffExceededError
    try:
        compute_late_penalty(
            due_at=due,
            grace_minutes=0,
            late_penalty_per_day_pct=10.0,
            hard_cutoff_at=due + timedelta(days=1),
            submitted_at=due + timedelta(days=2),
            raw_score=100.0,
        )
        assert False, "Expected HardCutoffExceededError"
    except HardCutoffExceededError:
        pass


def test_multilang_submissions_and_compile_error_via_api(client):
    alice_h = _auth_header(client, "alice@codegrader.edu", "student123")
    inst_h = _auth_header(client, "instructor@codegrader.edu", "instructor123")

    # Create assignment allowing only python and node (not java)
    created = client.post(
        "/api/courses/1/assignments",
        json={
            "title": "Sum Float Pair",
            "description": "Add two floats",
            "allowed_languages": ["python", "node"],
            "time_limit_ms": 3000,
            "max_score": 100.0,
            "comparator_type": "float_tolerance",
            "float_epsilon": 1e-4,
            "test_cases": [
                {"name": "Public Float", "stdin_text": "1.1 2.2\n", "expected_stdout": "3.3000", "is_hidden": False, "points": 50},
                {"name": "Hidden Float", "stdin_text": "0.1 0.2\n", "expected_stdout": "0.3", "is_hidden": True, "points": 50},
            ],
        },
        headers=inst_h,
    )
    assert created.status_code == 201
    aid = created.json()["id"]

    # Java rejected since not in allowed_languages
    rejected = client.post(
        f"/api/assignments/{aid}/submissions",
        json={"language": "java", "source_code": "public class Main {}"},
        headers=alice_h,
    )
    assert rejected.status_code == 400

    # Node submission passes float_tolerance despite 0.1 + 0.2 floating representation
    node_sub = client.post(
        f"/api/assignments/{aid}/submissions",
        json={
            "language": "node",
            "source_code": (
                "const fs = require('fs');\n"
                "const [a, b] = fs.readFileSync(0, 'utf8').trim().split(/\\s+/).map(Number);\n"
                "console.log(a + b);\n"
            ),
        },
        headers=alice_h,
    )
    assert node_sub.status_code == 201
    assert node_sub.json()["status"] == "passed"
    assert node_sub.json()["final_score"] == 100.0

    # Java compile error on Assignment 1 (which allows python, node, java)
    java_err = client.post(
        "/api/assignments/1/submissions",
        json={"language": "java", "source_code": "public class Main { broken }"},
        headers=alice_h,
    )
    assert java_err.status_code == 201
    assert java_err.json()["status"] == "compile_error"
    assert java_err.json()["compile_error_excerpt"] != ""


def test_late_submission_cutoff_and_batch_regrade_diffs(client):
    inst_h = _auth_header(client, "instructor@codegrader.edu", "instructor123")
    alice_h = _auth_header(client, "alice@codegrader.edu", "student123")
    bob_h = _auth_header(client, "bob@codegrader.edu", "student123")

    past_due = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat()
    created = client.post(
        "/api/courses/1/assignments",
        json={
            "title": "Echo Unordered",
            "description": "Echo words",
            "allowed_languages": ["python"],
            "comparator_type": "unordered_lines",
            "due_at": past_due,
            "grace_minutes": 0,
            "late_penalty_per_day_pct": 15.0,
            "grading_policy": "latest",
            "test_cases": [
                {"name": "Basic", "stdin_text": "a b\n", "expected_stdout": "b\na", "is_hidden": False, "points": 100},
            ],
        },
        headers=inst_h,
    )
    assert created.status_code == 201
    aid = created.json()["id"]
    tc_id = created.json()["test_cases"][0]["id"]

    # Alice submits late (2 days late -> 30% penalty -> raw 100 -> final 70)
    sub_a = client.post(
        f"/api/assignments/{aid}/submissions",
        json={"language": "python", "source_code": "for w in input().split(): print(w)"},
        headers=alice_h,
    )
    assert sub_a.status_code == 201
    sub_a_json = sub_a.json()
    assert sub_a_json["is_late"] is True
    assert sub_a_json["late_days"] == 2
    assert sub_a_json["raw_score"] == 100.0
    assert sub_a_json["late_penalty_pct"] == 30.0
    assert sub_a_json["final_score"] == 70.0

    # Bob submits wrong answer (0 pts)
    sub_b = client.post(
        f"/api/assignments/{aid}/submissions",
        json={"language": "python", "source_code": "print('wrong')"},
        headers=bob_h,
    )
    assert sub_b.status_code == 201
    assert sub_b.json()["raw_score"] == 0.0

    # Update test case points and expected output so Bob passes & Alice score scales, then batch regrade
    patch_tc = client.patch(
        f"/api/test-cases/{tc_id}",
        json={"expected_stdout": "wrong", "points": 50.0},
        headers=inst_h,
    )
    assert patch_tc.status_code == 200

    regrade_resp = client.post(
        f"/api/assignments/{aid}/regrade",
        json={"reason": "Updated expected output and points"},
        headers=inst_h,
    )
    assert regrade_resp.status_code == 200
    run = regrade_resp.json()
    assert run["total_submissions"] == 2
    assert run["changed_count"] == 2
    assert len(run["diffs"]) == 2

    # Hard cutoff blocks new submissions with 400
    cutoff_past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    client.patch(f"/api/assignments/{aid}", json={"hard_cutoff_at": cutoff_past}, headers=inst_h)
    blocked = client.post(
        f"/api/assignments/{aid}/submissions",
        json={"language": "python", "source_code": "print('wrong')"},
        headers=bob_h,
    )
    assert blocked.status_code == 400


def test_similarity_manual_grade_comments_zip_analytics_export_and_dry_run(client):
    inst_h = _auth_header(client, "instructor@codegrader.edu", "instructor123")
    alice_h = _auth_header(client, "alice@codegrader.edu", "student123")
    bob_h = _auth_header(client, "bob@codegrader.edu", "student123")

    # Dry-run on Assignment 1 does not add submission history
    before_subs = len(client.get("/api/assignments/1/submissions", headers=alice_h).json())
    dry = client.post(
        "/api/assignments/1/dry-run",
        json={"language": "python", "source_code": "print('0 1')"},
        headers=alice_h,
    )
    assert dry.status_code == 200
    dry_data = dry.json()
    assert len(dry_data["results"]) == 2  # only 2 public tests on Assignment 1
    assert all(not r["is_hidden"] for r in dry_data["results"])
    after_subs = len(client.get("/api/assignments/1/submissions", headers=alice_h).json())
    assert after_subs == before_subs

    # Similarity checker: Bob submits renamed-variable copy of Alice's Assignment 2 solution
    alice_code = (
        "import sys\n"
        "s = sys.stdin.read().strip()\n"
        "pairs = {')': '(', ']': '[', '}': '{'}\n"
        "stack = []\n"
        "ok = True\n"
        "for ch in s:\n"
        "    if ch in '([{':\n"
        "        stack.append(ch)\n"
        "    elif ch in pairs:\n"
        "        if not stack or stack.pop() != pairs[ch]:\n"
        "            ok = False\n"
        "            break\n"
        "print('VALID' if ok and not stack else 'INVALID')\n"
    )
    bob_renamed = (
        "# Totally different comments\n"
        "import sys\n"
        "text_val = sys.stdin.read().strip()\n"
        "matching = {')': '(', ']': '[', '}': '{'}\n"
        "buf = []\n"
        "valid_flag = True\n"
        "for token in text_val:\n"
        "    if token in '([{':\n"
        "        buf.append(token)\n"
        "    elif token in matching:\n"
        "        if not buf or buf.pop() != matching[token]:\n"
        "            valid_flag = False\n"
        "            break\n"
        "print('VALID' if valid_flag and not buf else 'INVALID')\n"
    )
    bob_sub = client.post(
        "/api/assignments/2/submissions",
        json={"language": "python", "source_code": bob_renamed},
        headers=bob_h,
    )
    assert bob_sub.status_code == 201
    bob_sub_id = bob_sub.json()["id"]

    sim_resp = client.get("/api/assignments/2/similarity?min_similarity=0.5", headers=inst_h)
    assert sim_resp.status_code == 200
    pairs = sim_resp.json()
    assert len(pairs) >= 1
    assert pairs[0]["similarity_score"] >= 0.85

    # Manual rubric adjustment & override requiring reason + inline comment
    bad_override = client.patch(
        f"/api/submissions/{bob_sub_id}/manual-grade",
        json={"override_score": 50.0, "override_reason": ""},
        headers=inst_h,
    )
    assert bad_override.status_code == 400

    good_manual = client.patch(
        f"/api/submissions/{bob_sub_id}/manual-grade",
        json={"manual_adjustment_points": -5.0, "override_score": 75.0, "override_reason": "Similarity review"},
        headers=inst_h,
    )
    assert good_manual.status_code == 200
    assert good_manual.json()["total_score"] == 75.0

    comment_resp = client.post(
        f"/api/submissions/{bob_sub_id}/comments",
        json={"line_number": 3, "comment_text": "Clean stack usage"},
        headers=inst_h,
    )
    assert comment_resp.status_code == 201
    assert comment_resp.json()["line_number"] == 3

    # Bulk Test-Case ZIP uploader
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("input_1.txt", "()\n")
        zf.writestr("output_1.txt", "VALID\n")
        zf.writestr("input_2.txt", "([)\n")
        zf.writestr("output_2.txt", "INVALID\n")
        zf.writestr(
            "manifest.json",
            json.dumps({
                "replace": False,
                "test_cases": [
                    {"name": "ZIP Public", "input_file": "input_1.txt", "output_file": "output_1.txt", "is_hidden": False, "points": 15},
                    {"name": "ZIP Hidden", "input_file": "input_2.txt", "output_file": "output_2.txt", "is_hidden": True, "points": 25},
                ],
            }),
        )
    zip_resp = client.post(
        "/api/assignments/2/test-cases/upload-zip",
        files={"file": ("tests.zip", buf.getvalue(), "application/zip")},
        headers=inst_h,
    )
    assert zip_resp.status_code == 201
    assert len(zip_resp.json()) == 2

    # Analytics & Gradebook CSV/JSON export
    analytics = client.get("/api/assignments/1/analytics", headers=inst_h)
    assert analytics.status_code == 200
    assert analytics.json()["total_submissions"] >= 2
    assert len(analytics.json()["test_stats"]) == 5

    csv_exp = client.get("/api/courses/1/gradebook/export?format=csv", headers=inst_h)
    assert csv_exp.status_code == 200
    assert "student_email" in csv_exp.text
    assert "alice@codegrader.edu" in csv_exp.text

    json_exp = client.get("/api/courses/1/gradebook/export?format=json", headers=inst_h)
    assert json_exp.status_code == 200
    assert len(json_exp.json()) == 9
