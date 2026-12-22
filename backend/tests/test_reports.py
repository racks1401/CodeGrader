import csv
import io

from app.services.similarity import _jaccard, build_shingles, tokenize_source


def similarity(a: str, b: str, language: str) -> float:
    return _jaccard(*(build_shingles(tokenize_source(code, language)) for code in (a, b)))[0]


def test_my_grades_only_shows_own_rows(client, login):
    rows = client.get("/api/courses/1/my-grades", headers=login("bob")).json()
    assert {r["student_email"] for r in rows} == {"bob@codegrader.edu"}
    two_sum = next(r for r in rows if r["assignment_id"] == 1)
    assert two_sum["submission_count"] == 2
    assert two_sum["effective_score"] == 80
    assert [m["status"] for m in two_sum["marks"]] == ["pass", "pass", "pass", "fail", "pass"]


def test_submission_list_is_light_and_scoped(client, login):
    mine = client.get("/api/assignments/1/submissions", headers=login("bob")).json()
    assert len(mine) == 2
    assert "source_code" not in mine[0]
    assert mine[0]["comment_count"] == 1
    everyone = client.get("/api/assignments/1/submissions", headers=login("instructor")).json()
    assert len({s["student_id"] for s in everyone}) == 3


def test_analytics_summary(client, login):
    data = client.get("/api/assignments/1/analytics", headers=login("instructor")).json()
    assert data["enrolled_count"] == 3
    assert data["submitted_count"] == 3
    assert sum(data["score_buckets"]) == 3
    assert sum(data["status_counts"].values()) == data["total_submissions"]
    assert data["average_score_pct"] == 60.0


def test_grid_export_and_formula_escaping(client, login):
    body = {"name": "=HYPERLINK(1)", "email": "sneaky@codegrader.edu", "password": "password123"}
    client.post("/api/auth/register", json=body)
    teacher = login("instructor")
    client.post("/api/courses/1/enrollments", json={"email": body["email"]}, headers=teacher)
    resp = client.get("/api/courses/1/gradebook/export?format=grid", headers=teacher)
    rows = list(csv.DictReader(io.StringIO(resp.content.decode("utf-8-sig"))))
    assert len(rows) == 4
    assert rows[-1]["student_name"] == "'=HYPERLINK(1)"
    assert rows[-1]["Two Sum I/O (100)"] == ""
    assert rows[0]["out_of"] == "300.0"


def test_similarity_survives_renames_and_extra_lines():
    original = "total = 0\nfor n in map(int, input().split()):\n    if n % 2 == 0:\n        total += n\nprint(total)\n"
    disguised = "import os\nanswer = 0\nfor value in map(int, input().split()):\n    if value % 2 == 0:\n        answer += value\nprint(answer)\n"
    unrelated = "words = input().lower().split()\nprint(sorted(set(words), key=words.index)[::-1])\n"
    assert similarity(original, disguised, "python") > 0.8
    assert similarity(original, unrelated, "python") < 0.3


def test_similarity_handles_code_that_does_not_tokenize():
    broken = "def f():\n        x = 1\n    y = 2\n  '''unclosed"
    assert build_shingles(tokenize_source(broken, "python"))


def test_similarity_reads_strings_and_private_fields():
    tokens = tokenize_source('class A { #x = "http://a.b"; } // note', "node")
    assert [t.text for t in tokens] == ["class", "A", "{", "#", "x", "=", "STR", ";", "}"]


def test_compare_view_marks_matching_lines(client, login):
    teacher = login("instructor")
    pair = client.get("/api/assignments/2/similarity?min_similarity=0.5", headers=teacher).json()[0]
    ids = {"a": pair["submission_a_id"], "b": pair["submission_b_id"]}
    data = client.get("/api/assignments/2/similarity/compare", params=ids, headers=teacher).json()
    assert data["similarity_score"] == pair["similarity_score"]
    assert len(data["a"]["matching_lines"]) > 5
    assert client.get("/api/assignments/1/similarity/compare", params=ids, headers=teacher).status_code == 404
    assert client.get("/api/assignments/2/similarity/compare", params=ids, headers=login("alice")).status_code == 403


def test_starter_code_does_not_count_as_similarity(client, login):
    teacher = login("instructor")
    starter = "import sys\nlines = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]\n"
    aid = client.post(
        "/api/courses/1/assignments",
        json={
            "title": "First line", "description": "x", "starter_code": {"python": starter},
            "test_cases": [{"name": "t", "stdin_text": "a", "expected_stdout": "a"}],
        },
        headers=teacher,
    ).json()["id"]
    for who, tail in (("alice", "print(lines[0])"), ("bob", "for x in lines:\n    print(x)\n    break")):
        client.post(f"/api/assignments/{aid}/submissions", json={"source_code": starter + tail}, headers=login(who))
    pairs = client.get(f"/api/assignments/{aid}/similarity", headers=teacher).json()
    assert pairs[0]["similarity_score"] < 0.4


def test_comment_must_point_at_a_real_line(client, login):
    teacher = login("instructor")
    sub = client.get("/api/assignments/1/submissions", headers=teacher).json()[0]
    url = f"/api/submissions/{sub['id']}/comments"
    assert client.post(url, json={"line_number": 999, "comment_text": "x"}, headers=teacher).status_code == 400
    assert client.post(url, json={"line_number": 1, "comment_text": "  "}, headers=teacher).status_code == 422


def test_non_finite_scores_are_refused(client, login):
    resp = client.patch(
        "/api/submissions/1/manual-grade",
        content='{"manual_adjustment_points": NaN}',
        headers={**login("instructor"), "Content-Type": "application/json"},
    )
    assert resp.status_code == 422
