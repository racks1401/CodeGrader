import pytest

from app.config import settings


def register(client, email="new@codegrader.edu", **extra):
    body = {"name": "New Person", "email": email, "password": "password123", **extra}
    return client.post("/api/auth/register", json=body)


def headers_of(resp):
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_default_secret_is_not_the_published_one():
    assert settings.jwt_secret
    assert "dev-secret" not in settings.jwt_secret


@pytest.mark.parametrize("bad", [{"email": "nope"}, {"name": "  "}, {"password": "short"}])
def test_registration_checks_input(client, bad):
    assert register(client, **bad).status_code == 422


def test_duplicate_email_ignores_case(client):
    assert register(client).status_code == 201
    assert register(client, email=" NEW@codegrader.edu ").status_code == 400


def test_instructor_code(client, monkeypatch):
    monkeypatch.setattr(settings, "instructor_signup_code", "staff-only")
    assert register(client, role="instructor").status_code == 403
    assert register(client, role="instructor", instructor_code="staff-only").status_code == 201
    assert client.get("/api/meta").json()["instructor_code_required"] is True


def test_repeated_wrong_passwords_are_blocked(client):
    attempt = {"email": "alice@codegrader.edu", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=attempt).status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]


def test_change_password(client, login):
    alice = login("alice")
    body = {"current_password": "wrong", "new_password": "brand-new-pass"}
    assert client.post("/api/auth/password", json=body, headers=alice).status_code == 400
    body["current_password"] = "student123"
    assert client.post("/api/auth/password", json=body, headers=alice).status_code == 204
    again = {"email": "alice@codegrader.edu", "password": "brand-new-pass"}
    assert client.post("/api/auth/login", json=again).status_code == 200


def test_join_code_flow(client, login):
    teacher = login("instructor")
    code = client.get("/api/courses/1", headers=teacher).json()["join_code"]
    student = headers_of(register(client))
    assert client.post("/api/courses/join", json={"join_code": "WRONGONE"}, headers=student).status_code == 404

    joined = client.post("/api/courses/join", json={"join_code": code.lower()}, headers=student)
    assert joined.status_code == 200
    assert joined.json()["join_code"] is None
    assert client.post("/api/courses/join", json={"join_code": code}, headers=student).status_code == 400
    assert client.post("/api/courses/join", json={"join_code": code}, headers=teacher).status_code == 403

    fresh = client.post("/api/courses/1/join-code", headers=teacher).json()["join_code"]
    assert fresh != code


def test_bulk_enroll_reports_each_email(client, login):
    register(client)
    result = client.post(
        "/api/courses/1/enrollments/bulk",
        json={"emails": ["NEW@codegrader.edu", "alice@codegrader.edu", "ghost@codegrader.edu", " "]},
        headers=login("instructor"),
    ).json()
    assert [e["student_email"] for e in result["enrolled"]] == ["new@codegrader.edu"]
    assert result["already_enrolled"] == ["alice@codegrader.edu"]
    assert result["not_found"] == ["ghost@codegrader.edu"]


def test_course_edit_and_delete_belong_to_the_owner(client, login):
    other = headers_of(register(client, role="instructor"))
    assert client.patch("/api/courses/1", json={"title": "Taken"}, headers=other).status_code == 403
    assert client.delete("/api/courses/1", headers=other).status_code == 403
    teacher = login("instructor")
    assert client.patch("/api/courses/1", json={"title": "Renamed"}, headers=teacher).json()["title"] == "Renamed"
    assert client.delete("/api/courses/1", headers=teacher).status_code == 204
    assert client.get("/api/courses", headers=teacher).json() == []


def test_students_do_not_see_draft_assignments(client, login):
    client.patch("/api/assignments/3", json={"is_published": False}, headers=login("instructor"))
    alice = login("alice")
    assert client.get("/api/courses", headers=alice).json()[0]["assignment_count"] == 2
    assert len(client.get("/api/courses/1/assignments", headers=alice).json()) == 2
    assert client.get("/api/assignments/3", headers=alice).status_code == 403
