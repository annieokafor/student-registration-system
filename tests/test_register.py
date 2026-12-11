import pytest
from sqlmodel import select

from models import Student, User
from schemas import Role
from security import verify_password
from tests.conftest import PASSWORD, STUDENT

PROFILE = {k: v for k, v in STUDENT.items() if k != "password"}


def register(client, **overrides):
    return client.post("/auth/register", json={**STUDENT, **overrides})


def test_register_creates_a_student_account_and_profile(client, session):
    response = register(client, track="Applied Mathematics", level="100")
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == STUDENT["email"]
    assert (body["track"], body["level"]) == ("Applied Mathematics", "100")
    assert "password" not in body and "hashed_password" not in body

    user = session.exec(select(User).where(User.email == STUDENT["email"])).one()
    assert user.role == Role.STUDENT and user.is_active
    assert user.hashed_password.startswith("$argon2id$") and verify_password(PASSWORD, user.hashed_password)
    assert user.student.id == body["id"]


def test_register_needs_no_login(client):
    assert register(client).status_code == 201          # no Authorization header at all


def test_registered_student_can_log_in_and_see_themselves(client):
    student = register(client, email="New.Student@Uni.edu").json()
    response = client.post("/token", data={"username": "new.student@uni.edu", "password": PASSWORD})
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    me = client.get("/users/me", headers=headers).json()
    assert me["role"] == "student" and me["student_id"] == student["id"]
    assert client.get(f"/student/{student['id']}", headers=headers).status_code == 200
    assert client.get("/student/", headers=headers).status_code == 403   # still only a student


@pytest.mark.parametrize("injected", [
    {"role": "admin"},
    {"role": "registrar"},
    {"role": "student"},           # even the "right" value: role is never read from the body
    {"is_active": False},
    {"user_id": 1},
    {"hashed_password": "$argon2id$x"},
])
def test_role_and_account_fields_cannot_be_injected(client, session, injected):
    response = register(client, **injected)
    assert response.status_code == 422
    assert session.exec(select(User)).first() is None   # nothing was created


def test_registration_never_creates_staff(client, session):
    register(client)
    register(client, email="second@uni.edu")
    assert {user.role for user in session.exec(select(User)).all()} == {Role.STUDENT}


def test_duplicate_email_is_409(client, session, registrar):
    assert register(client).status_code == 201
    assert register(client).status_code == 409
    assert register(client, email="ANNIE54@gmail.com").status_code == 409   # case doesn't matter
    assert register(client, email="registrar@uni.edu").status_code == 409   # staff emails are taken too
    assert len(session.exec(select(Student)).all()) == 1


@pytest.mark.parametrize("change", [
    {"password": "short"},
    {"email": "not-an-email"},
    {"track": "Astrology"},
    {"level": "400"},
    {"age": 0},
])
def test_register_validation(client, change):
    assert register(client, **change).status_code == 422


def test_track_and_level_are_fixed_after_registration_except_for_admins(client, admin_headers):
    student = register(client, track="Biophotonics", level="100").json()
    token = client.post("/token", data={"username": STUDENT["email"], "password": PASSWORD}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    url = f"/student/{student['id']}"

    assert client.patch(url, json={"track": "Material Science"}, headers=headers).status_code == 403
    assert client.patch(url, json={"level": "300"}, headers=headers).status_code == 403
    assert client.put(url, json={**PROFILE, "track": "Biophotonics", "level": "300"}, headers=headers).status_code == 403

    response = client.patch(url, json={"track": "Material Science", "level": "300"}, headers=admin_headers)
    assert response.status_code == 200
    assert (response.json()["track"], response.json()["level"]) == ("Material Science", "300")


def test_admin_only_create_route_is_unchanged(client, registrar_headers):
    assert client.post("/student/", json=STUDENT).status_code == 401
    assert client.post("/student/", json=STUDENT, headers=registrar_headers).status_code == 403


# ---------------------------------------------------------------- email changes after registration

def test_student_email_change_updates_the_account_row(client, session):
    student = register(client).json()
    token = client.post("/token", data={"username": STUDENT["email"], "password": PASSWORD}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = client.patch(f"/student/{student['id']}", json={"email": "Changed@Uni.edu"}, headers=headers)
    assert response.status_code == 200 and response.json()["email"] == "changed@uni.edu"

    session.expire_all()
    user = session.get(Student, student["id"]).user
    assert user.email == "changed@uni.edu"                     # user.email is the one stored email
    assert session.exec(select(User).where(User.email == STUDENT["email"])).first() is None
    assert client.get("/users/me", headers=headers).json()["email"] == "changed@uni.edu"


def test_student_email_change_to_a_taken_email_is_409_and_changes_nothing(client, session, registrar):
    register(client, email="other@uni.edu")
    student = register(client).json()
    token = client.post("/token", data={"username": STUDENT["email"], "password": PASSWORD}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    url = f"/student/{student['id']}"

    for taken in ("other@uni.edu", "OTHER@uni.edu", "registrar@uni.edu"):
        assert client.patch(url, json={"email": taken}, headers=headers).status_code == 409
        assert client.put(url, json={**PROFILE, "email": taken}, headers=headers).status_code == 409

    session.expire_all()
    assert session.get(Student, student["id"]).user.email == STUDENT["email"]
