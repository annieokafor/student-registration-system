import pytest

from schemas import Role
from tests.conftest import create_user


def test_admin_creates_staff_who_can_log_in(client, admin_headers, login):
    response = client.post("/users/", headers=admin_headers,
                           json={"email": "New.Reg@Uni.edu", "password": "long-enough-pw", "role": "registrar"})
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.reg@uni.edu" and body["role"] == "registrar" and body["student_id"] is None
    headers = login("new.reg@uni.edu", "long-enough-pw")
    assert client.get("/users/me", headers=headers).json()["role"] == "registrar"


@pytest.mark.parametrize("body", [
    {"email": "x@uni.edu", "password": "long-enough-pw", "role": "student"},   # students come with a profile
    {"email": "x@uni.edu", "password": "short", "role": "registrar"},
    {"email": "x@uni.edu", "password": "long-enough-pw", "role": "superuser"},
    {"email": "x@uni.edu", "password": "long-enough-pw", "role": "admin", "is_active": False},
])
def test_create_staff_validation(client, admin_headers, body):
    assert client.post("/users/", json=body, headers=admin_headers).status_code == 422


def test_create_staff_duplicate_email_is_409(client, admin_headers, student):
    body = {"email": student["email"], "password": "long-enough-pw", "role": "registrar"}
    assert client.post("/users/", json=body, headers=admin_headers).status_code == 409


def test_list_users_with_role_filter(client, admin_headers, registrar, student):
    all_users = client.get("/users/", headers=admin_headers).json()
    assert [u["role"] for u in all_users] == ["admin", "registrar", "student"]
    students = client.get("/users/", params={"role": "student"}, headers=admin_headers).json()
    assert [u["student_id"] for u in students] == [student["id"]]
    assert len(client.get("/users/", params={"limit": 1}, headers=admin_headers).json()) == 1


def test_admin_changes_staff_role_and_status(client, admin_headers, registrar):
    response = client.patch(f"/users/{registrar.id}", json={"role": "admin"}, headers=admin_headers)
    assert response.status_code == 200 and response.json()["role"] == "admin"
    response = client.patch(f"/users/{registrar.id}", json={"is_active": False}, headers=admin_headers)
    assert response.status_code == 200 and response.json()["is_active"] is False


def test_student_accounts_cannot_change_role_and_staff_cannot_become_students(client, admin_headers, registrar,
                                                                               student_headers):
    student_user_id = client.get("/users/me", headers=student_headers).json()["id"]
    assert client.patch(f"/users/{student_user_id}", json={"role": "admin"}, headers=admin_headers).status_code == 409
    assert client.patch(f"/users/{registrar.id}", json={"role": "student"}, headers=admin_headers).status_code == 409


def test_admin_cannot_change_their_own_role_or_status(client, admin, admin_headers):
    assert client.patch(f"/users/{admin.id}", json={"role": "registrar"}, headers=admin_headers).status_code == 403
    assert client.patch(f"/users/{admin.id}", json={"is_active": False}, headers=admin_headers).status_code == 403
    assert client.get("/users/me", headers=admin_headers).json()["role"] == "admin"


def test_patch_user_validation_and_404(client, session, admin_headers):
    other = create_user(session, "other.admin@uni.edu", Role.ADMIN)
    assert client.patch(f"/users/{other.id}", json={"role": None}, headers=admin_headers).status_code == 422
    assert client.patch(f"/users/{other.id}", json={"email": "x@uni.edu"}, headers=admin_headers).status_code == 422
    assert client.patch("/users/999", json={"is_active": False}, headers=admin_headers).status_code == 404
