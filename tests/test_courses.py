from models import Course
from tests.conftest import COURSE


def test_create_and_read_course(client, registrar_headers):
    response = client.post("/courses/", json=COURSE, headers=registrar_headers)
    assert response.status_code == 201
    course = response.json()
    assert course == {**COURSE, "tags": ["python"], "id": course["id"]}
    assert client.get(f"/courses/{course['id']}").json() == course
    assert client.get("/courses/999").status_code == 404


def test_course_validation(client, admin_headers):
    assert client.post("/courses/", json={**COURSE, "code": "phy262"}, headers=admin_headers).status_code == 422
    assert client.post("/courses/", json={**COURSE, "credits": 4}, headers=admin_headers).status_code == 422
    assert client.post("/courses/", json={**COURSE, "CourseName": "old field"}, headers=admin_headers).status_code == 422


def test_duplicate_course_code_is_409(client, admin_headers, make_course):
    make_course()
    assert client.post("/courses/", json={**COURSE, "name": "Another"}, headers=admin_headers).status_code == 409


def test_list_courses_pagination_and_filters(client, make_course):
    make_course(code="PHY101", name="Mechanics", lecturer="Dr. Mensah", credits=3, tags=["Physics"])
    make_course(code="MAT201", name="Calculus", lecturer="Dr. Boateng", credits=2, tags=["Math", "Core"])
    make_course(code="CSC110", name="Python", lecturer="Dr. Mensah", credits=1, tags=["Python", "Core"])

    codes = lambda params: [c["code"] for c in client.get("/courses/", params=params).json()]
    assert codes({"skip": 0, "limit": 2}) == ["PHY101", "MAT201"]
    assert codes({"skip": 2, "limit": 2}) == ["CSC110"]
    assert codes({"lecturer": "mensah"}) == ["PHY101", "CSC110"]
    assert codes({"credits": 2}) == ["MAT201"]
    assert codes({"code": "CSC110"}) == ["CSC110"]
    assert codes({"tag": "Core"}) == ["MAT201", "CSC110"]
    assert codes({"tag": ["Physics", "Math"]}) == ["PHY101", "MAT201"]
    assert codes({"order_by": "code"}) == ["CSC110", "MAT201", "PHY101"]
    assert client.get("/courses/", params={"limit": 101}).status_code == 422


def test_put_patch_delete_course(client, registrar_headers, make_course):
    course = make_course()
    other = make_course(code="MAT201")

    replaced = {**COURSE, "name": "Renamed", "credits": 3, "tags": []}
    response = client.put(f"/courses/{course['id']}", json=replaced, headers=registrar_headers)
    assert response.status_code == 200
    assert response.json() == {**replaced, "id": course["id"]}

    response = client.patch(f"/courses/{course['id']}", json={"lecturer": "Dr. New", "tags": ["A", "B"]}, headers=registrar_headers)
    assert response.status_code == 200
    assert response.json()["lecturer"] == "Dr. New" and response.json()["tags"] == ["a", "b"]
    assert response.json()["name"] == "Renamed"

    assert client.patch(f"/courses/{course['id']}", json={"code": "MAT201"}, headers=registrar_headers).status_code == 409
    assert client.put(f"/courses/{other['id']}", json=COURSE, headers=registrar_headers).status_code == 409
    assert client.put(f"/courses/{course['id']}", json={"name": "x"}, headers=registrar_headers).status_code == 422
    assert client.patch("/courses/999", json={"credits": 1}, headers=registrar_headers).status_code == 404

    assert client.delete(f"/courses/{course['id']}", headers=registrar_headers).status_code == 204
    assert client.get(f"/courses/{course['id']}").status_code == 404
    assert client.delete(f"/courses/{course['id']}", headers=registrar_headers).status_code == 404


def test_timetable_uses_new_course_fields(client, registrar_headers):
    response = client.post(
        "/courses/timetable/",
        params={"duration": "PT2H", "day": "Monday"},
        json={"courseInfo": COURSE, "startTime": "2026-01-05T08:00:00", "endTime": "2026-01-05T10:00:00"},
        headers=registrar_headers,
    )
    assert response.status_code == 201


def test_tags_are_normalised_on_create(client, admin_headers):
    response = client.post("/courses/", json={**COURSE, "tags": [" Python ", "python", "PYTHON", "Core", "", "  "]}, headers=admin_headers)
    assert response.status_code == 201
    assert response.json()["tags"] == ["python", "core"]


def test_tags_are_normalised_on_put_and_patch(client, registrar_headers, make_course):
    course = make_course()
    response = client.put(f"/courses/{course['id']}", json={**COURSE, "tags": ["Lab ", " LAB", "Physics"]}, headers=registrar_headers)
    assert response.json()["tags"] == ["lab", "physics"]

    response = client.patch(f"/courses/{course['id']}", json={"tags": ["Core", "core ", " Intro"]}, headers=registrar_headers)
    assert response.json()["tags"] == ["core", "intro"]
    # A PATCH that leaves tags out keeps them.
    response = client.patch(f"/courses/{course['id']}", json={"credits": 1}, headers=registrar_headers)
    assert response.json()["tags"] == ["core", "intro"]


def test_normalised_tags_are_what_is_stored(client, session, make_course):
    course = make_course(tags=[" Data Science ", "data science"])
    session.expire_all()
    assert session.get(Course, course["id"]).tags == ["data science"]


def test_tag_filter_ignores_case_and_whitespace(client, make_course):
    make_course(code="PHY101", tags=["Physics", "Core"])
    make_course(code="MAT201", tags=["math"])

    codes = lambda params: [c["code"] for c in client.get("/courses/", params=params).json()]
    assert codes({"tag": "PHYSICS"}) == ["PHY101"]
    assert codes({"tag": "  core "}) == ["PHY101"]
    assert codes({"tag": ["Math", "CORE"]}) == ["PHY101", "MAT201"]
    assert codes({"tag": "chemistry"}) == []


def test_course_reads_are_public(client, make_course):
    course = make_course()
    assert client.get("/courses/").status_code == 200
    assert client.get(f"/courses/{course['id']}").json() == course
