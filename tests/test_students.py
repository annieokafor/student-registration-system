from sqlmodel import select

from models import Student
from security import verify_password
from tests.conftest import STUDENT


def test_create_student_hashes_password_and_hides_it(client, session):
    response = client.post("/student/", json=STUDENT)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] > 0
    assert body["email"] == STUDENT["email"]
    assert "password" not in body and "hashed_password" not in body

    stored = session.exec(select(Student)).one()
    assert stored.hashed_password != STUDENT["password"]
    assert verify_password(STUDENT["password"], stored.hashed_password)


def test_duplicate_email_is_409_even_with_different_case(client, make_student):
    make_student()
    response = client.post("/student/", json={**STUDENT, "email": "ANNIE54@gmail.com"})
    assert response.status_code == 409


def test_create_student_rejects_unknown_fields_and_bad_values(client):
    assert client.post("/student/", json={**STUDENT, "is_admin": True}).status_code == 422
    assert client.post("/student/", json={**STUDENT, "track": "Astrology"}).status_code == 422
    assert client.post("/student/", json={**STUDENT, "email": "not-an-email"}).status_code == 422


def test_read_student_and_404(client, make_student):
    student = make_student()
    assert client.get(f"/student/{student['id']}").json() == student
    assert client.get("/student/999").status_code == 404
    assert client.get("/student/0").status_code == 422


def test_list_pagination_skip_zero_and_limit_cap(client, make_student):
    for i in range(5):
        make_student(name=f"Student {i}", email=f"s{i}@example.com")

    first = client.get("/student/", params={"skip": 0, "limit": 2}).json()
    second = client.get("/student/", params={"skip": 2, "limit": 2}).json()
    last = client.get("/student/", params={"skip": 4, "limit": 2}).json()
    assert [s["name"] for s in first] == ["Student 0", "Student 1"]
    assert [s["name"] for s in second] == ["Student 2", "Student 3"]
    assert [s["name"] for s in last] == ["Student 4"]
    assert len(client.get("/student/").json()) == 5

    assert client.get("/student/", params={"limit": 100}).status_code == 200
    assert client.get("/student/", params={"limit": 101}).status_code == 422
    assert client.get("/student/", params={"limit": 0}).status_code == 422
    assert client.get("/student/", params={"skip": -1}).status_code == 422


def test_list_filters_and_ordering(client, make_student):
    make_student(name="Zara Mensah", email="zara@example.com", track="Biophotonics", level="100")
    make_student(name="Kofi Boateng", email="kofi@example.com", track="Applied Mathematics", level="200")

    names = lambda params: [s["name"] for s in client.get("/student/", params=params).json()]
    assert names({"name": "zara"}) == ["Zara Mensah"]
    assert names({"track": "Applied Mathematics"}) == ["Kofi Boateng"]
    assert names({"level": "100"}) == ["Zara Mensah"]
    assert names({"email": "KOFI@example.com"}) == ["Kofi Boateng"]
    assert names({"order_by": "name"}) == ["Kofi Boateng", "Zara Mensah"]
    assert client.get("/student/", params={"unknown": "x"}).status_code == 422


def test_put_replaces_all_fields(client, make_student):
    student = make_student()
    new = {k: v for k, v in STUDENT.items() if k != "password"}
    new.update(name="New Name", age=30, email="new@example.com", level="100")

    response = client.put(f"/student/{student['id']}", json=new)
    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["age"], body["email"], body["level"]) == ("New Name", 30, "new@example.com", "100")

    partial = {"name": "Only Name"}
    assert client.put(f"/student/{student['id']}", json=partial).status_code == 422
    assert client.put("/student/999", json=new).status_code == 404


def test_put_and_patch_email_conflict(client, make_student):
    first = make_student()
    second = make_student(email="other@example.com")
    new = {k: v for k, v in STUDENT.items() if k != "password"}

    assert client.put(f"/student/{second['id']}", json=new).status_code == 409
    assert client.patch(f"/student/{second['id']}", json={"email": STUDENT["email"]}).status_code == 409
    # Keeping your own email is not a conflict.
    assert client.put(f"/student/{first['id']}", json=new).status_code == 200


def test_patch_changes_only_sent_fields(client, make_student):
    student = make_student()
    response = client.patch(f"/student/{student['id']}", json={"age": 21})
    assert response.status_code == 200
    assert response.json() == {**student, "age": 21}

    assert client.patch(f"/student/{student['id']}", json={"name": None}).status_code == 422
    assert client.patch(f"/student/{student['id']}", json={"password": "x"}).status_code == 422
    assert client.patch("/student/999", json={"age": 21}).status_code == 404


def test_delete_student(client, make_student):
    student = make_student()
    assert client.delete(f"/student/{student['id']}").status_code == 204
    assert client.get(f"/student/{student['id']}").status_code == 404
    assert client.delete(f"/student/{student['id']}").status_code == 404


def test_static_student_routes_still_win_over_id_route(client):
    assert client.get("/student/register/").status_code == 401
    assert client.get("/student/verify-header/").status_code == 403
    assert client.get("/student/verify-header/", headers={"x-app-secret-key": "test-secret"}).status_code == 200
    assert client.post("/student/login/", data={"username": "a", "password": "b"}).status_code == 200
    assert client.get("/student/preferences/").status_code == 200
