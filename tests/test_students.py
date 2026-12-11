import pytest
from sqlmodel import select

from models import Student, User
from schemas import Role
from security import verify_password
from tests.conftest import PASSWORD, STUDENT

PROFILE = {k: v for k, v in STUDENT.items() if k != "password"}


# ---------------------------------------------------------------- admin: create

def test_create_student_makes_an_account_with_an_argon2_hash(client, session, admin_headers):
    response = client.post("/student/", json=STUDENT, headers=admin_headers)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0 and body["email"] == STUDENT["email"] and body["profile_picture"] is None
    assert "password" not in body and "hashed_password" not in body

    user = session.exec(select(User).where(User.email == STUDENT["email"])).one()
    assert user.role == Role.STUDENT
    assert user.hashed_password.startswith("$argon2id$")
    assert verify_password(PASSWORD, user.hashed_password)
    assert user.student.id == body["id"]


def test_new_student_can_log_in(client, student, login):
    headers = login(STUDENT["email"])
    assert client.get(f"/student/{student['id']}", headers=headers).status_code == 200


def test_duplicate_email_is_409_across_all_accounts(client, admin_headers, registrar, make_student):
    make_student()
    assert client.post("/student/", json={**STUDENT, "email": "ANNIE54@gmail.com"},
                       headers=admin_headers).status_code == 409
    # Emails are unique across students and staff, since they are the login name.
    assert client.post("/student/", json={**STUDENT, "email": "registrar@uni.edu"},
                       headers=admin_headers).status_code == 409


@pytest.mark.parametrize("change", [
    {"is_admin": True},
    {"role": "admin"},
    {"track": "Astrology"},
    {"email": "not-an-email"},
    {"password": "short"},
])
def test_create_student_validation(client, admin_headers, change):
    assert client.post("/student/", json={**STUDENT, **change}, headers=admin_headers).status_code == 422


# ---------------------------------------------------------------- staff: read and list

def test_read_student_and_404(client, admin_headers, student):
    assert client.get(f"/student/{student['id']}", headers=admin_headers).json() == student
    assert client.get("/student/999", headers=admin_headers).status_code == 404
    assert client.get("/student/0", headers=admin_headers).status_code == 422


def test_list_pagination_skip_zero_and_limit_cap(client, registrar_headers, make_student):
    for i in range(5):
        make_student(name=f"Student {i}", email=f"s{i}@example.com")

    def names(params):
        return [s["name"] for s in client.get("/student/", params=params, headers=registrar_headers).json()]

    assert names({"skip": 0, "limit": 2}) == ["Student 0", "Student 1"]
    assert names({"skip": 2, "limit": 2}) == ["Student 2", "Student 3"]
    assert names({"skip": 4, "limit": 2}) == ["Student 4"]
    assert len(names({})) == 5
    for bad in ({"limit": 101}, {"limit": 0}, {"skip": -1}):
        assert client.get("/student/", params=bad, headers=registrar_headers).status_code == 422


def test_list_filters_and_ordering(client, registrar_headers, make_student):
    make_student(name="Zara Mensah", email="zara@example.com", track="Biophotonics", level="100")
    make_student(name="Kofi Boateng", email="kofi@example.com", track="Applied Mathematics", level="200")

    def names(params):
        return [s["name"] for s in client.get("/student/", params=params, headers=registrar_headers).json()]

    assert names({"name": "zara"}) == ["Zara Mensah"]
    assert names({"track": "Applied Mathematics"}) == ["Kofi Boateng"]
    assert names({"level": "100"}) == ["Zara Mensah"]
    assert names({"email": "KOFI@example.com"}) == ["Kofi Boateng"]
    assert names({"order_by": "name"}) == ["Kofi Boateng", "Zara Mensah"]
    assert names({"order_by": "email"}) == ["Kofi Boateng", "Zara Mensah"]
    assert client.get("/student/", params={"unknown": "x"}, headers=registrar_headers).status_code == 422


# ---------------------------------------------------------------- admin: update and delete

def test_admin_put_replaces_all_fields(client, admin_headers, student):
    new = {**PROFILE, "name": "New Name", "age": 30, "email": "new@example.com", "level": "100",
           "program": "Maths", "track": "Applied Mathematics"}
    response = client.put(f"/student/{student['id']}", json=new, headers=admin_headers)
    assert response.status_code == 200
    assert {k: response.json()[k] for k in new} == new

    assert client.put(f"/student/{student['id']}", json={"name": "Only Name"}, headers=admin_headers).status_code == 422
    assert client.put("/student/999", json=new, headers=admin_headers).status_code == 404


def test_admin_patch_changes_only_sent_fields(client, admin_headers, student):
    response = client.patch(f"/student/{student['id']}", json={"age": 21, "level": "100"}, headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {**student, "age": 21, "level": "100"}

    for bad in ({"name": None}, {"password": "new-password"}, {"role": "admin"}):
        assert client.patch(f"/student/{student['id']}", json=bad, headers=admin_headers).status_code == 422
    assert client.patch("/student/999", json={"age": 21}, headers=admin_headers).status_code == 404


def test_put_and_patch_email_conflict(client, admin_headers, make_student):
    make_student()
    second = make_student(email="other@example.com")
    assert client.put(f"/student/{second['id']}", json=PROFILE, headers=admin_headers).status_code == 409
    assert client.patch(f"/student/{second['id']}", json={"email": STUDENT["email"]},
                        headers=admin_headers).status_code == 409
    # Keeping your own email is not a conflict.
    assert client.put(f"/student/{second['id']}", json={**PROFILE, "email": "other@example.com"},
                      headers=admin_headers).status_code == 200


def test_delete_student_removes_their_account(client, session, admin_headers, student):
    assert client.delete(f"/student/{student['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/student/{student['id']}", headers=admin_headers).status_code == 404
    assert session.exec(select(User).where(User.email == STUDENT["email"])).first() is None
    assert client.post("/token", data={"username": STUDENT["email"], "password": PASSWORD}).status_code == 401
    assert client.delete(f"/student/{student['id']}", headers=admin_headers).status_code == 404


# ---------------------------------------------------------------- students on their own profile

def test_student_can_change_name_age_and_request_an_email_change(client, student, student_headers, login,
                                                                  outbox):
    response = client.patch(f"/student/{student['id']}", headers=student_headers,
                            json={"name": "Annie O.", "age": 21, "email": "annie.new@uni.edu"})
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["age"]) == ("Annie O.", 21)
    # The new email waits for confirmation (see test_email_change.py); the old one still logs in.
    assert (body["email"], body["pending_email"]) == (STUDENT["email"], "annie.new@uni.edu")
    login(STUDENT["email"])
    client.get("/auth/verify", params={"token": outbox.last_token("annie.new@uni.edu")})
    login("annie.new@uni.edu")


@pytest.mark.parametrize("change", [
    {"program": "Maths"},
    {"track": "Applied Mathematics"},
    {"level": "100"},
])
def test_student_cannot_change_academic_fields(client, student, student_headers, change):
    response = client.patch(f"/student/{student['id']}", json=change, headers=student_headers)
    assert response.status_code == 403
    assert client.put(f"/student/{student['id']}", json={**PROFILE, **change},
                      headers=student_headers).status_code == 403


def test_student_may_resend_academic_fields_unchanged(client, student, student_headers):
    unchanged = {"program": student["program"], "track": student["track"], "level": student["level"], "age": 25}
    assert client.patch(f"/student/{student['id']}", json=unchanged, headers=student_headers).status_code == 200
    assert client.put(f"/student/{student['id']}", json={**PROFILE, "name": "Annie"},
                      headers=student_headers).status_code == 200


def test_student_cannot_change_their_role(client, session, student, student_headers):
    for method in ("PATCH", "PUT"):
        body = {"role": "admin"} if method == "PATCH" else {**PROFILE, "role": "admin"}
        response = client.request(method, f"/student/{student['id']}", json=body, headers=student_headers)
        assert response.status_code == 422, method
    user = session.exec(select(User).where(User.email == STUDENT["email"])).one()
    assert client.patch(f"/users/{user.id}", json={"role": "admin"}, headers=student_headers).status_code == 403
    assert client.get("/users/me", headers=student_headers).json()["role"] == "student"


def test_student_email_change_conflict(client, student, student_headers, make_student):
    make_student(email="taken@uni.edu")
    assert client.patch(f"/student/{student['id']}", json={"email": "taken@uni.edu"},
                        headers=student_headers).status_code == 409


def test_student_gets_403_not_404_for_other_ids(client, student_headers):
    # A 404 here would tell a student which other IDs exist.
    assert client.get("/student/9999", headers=student_headers).status_code == 403
    assert client.patch("/student/9999", json={"age": 30}, headers=student_headers).status_code == 403


def test_preferences_route_is_unchanged(client):
    client.cookies.set("theme", "dark")
    response = client.get("/student/preferences/")
    assert response.status_code == 200
    assert response.json()["userpreferences"]["theme"] == "dark"
