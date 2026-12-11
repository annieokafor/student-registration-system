import pytest
from sqlalchemy.exc import IntegrityError

from models import Enrollment


def test_enroll_list_and_unenroll(client, make_student, make_course):
    student = make_student()
    course = make_course()

    response = client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"], "semester": 1})
    assert response.status_code == 201
    enrollment = response.json()
    assert enrollment["student_id"] == student["id"]
    assert enrollment["course_id"] == course["id"]
    assert enrollment["semester"] == 1 and enrollment["active"] is True

    assert client.get(f"/courses/{course['id']}/students").json() == [student]
    assert client.get(f"/student/{student['id']}/courses").json() == [course]

    assert client.delete(f"/courses/{course['id']}/enroll/{student['id']}").status_code == 204
    assert client.get(f"/courses/{course['id']}/students").json() == []
    assert client.delete(f"/courses/{course['id']}/enroll/{student['id']}").status_code == 404


def test_semester_defaults_to_2(client, make_student, make_course):
    student, course = make_student(), make_course()
    response = client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"]})
    assert response.status_code == 201
    assert response.json()["semester"] == 2


@pytest.mark.parametrize("semester", [0, 3, -1, "1", "One", True, 1.0, 1.5, None])
def test_semester_must_be_integer_1_or_2(client, make_student, make_course, semester):
    student, course = make_student(), make_course()
    response = client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"], "semester": semester})
    assert response.status_code == 422, response.text


def test_database_rejects_invalid_semester(session, make_student, make_course):
    # The CHECK constraint guards the table even if a row bypasses the API models.
    student, course = make_student(), make_course()
    session.add(Enrollment(student_id=student["id"], course_id=course["id"], semester=3))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_duplicate_enrollment_is_409(client, make_student, make_course):
    student, course = make_student(), make_course()
    body = {"student_id": student["id"]}
    assert client.post(f"/courses/{course['id']}/enroll", json=body).status_code == 201
    assert client.post(f"/courses/{course['id']}/enroll", json=body).status_code == 409


def test_enroll_missing_records_is_404(client, make_student, make_course):
    student, course = make_student(), make_course()
    assert client.post("/courses/999/enroll", json={"student_id": student["id"]}).status_code == 404
    assert client.post(f"/courses/{course['id']}/enroll", json={"student_id": 999}).status_code == 404
    assert client.get("/courses/999/students").status_code == 404
    assert client.get("/student/999/courses").status_code == 404
    assert client.delete(f"/courses/999/enroll/{student['id']}").status_code == 404


def test_enroll_body_takes_ids_not_embedded_objects(client, make_student, make_course):
    course = make_course()
    student = make_student()
    embedded = {"student": student, "student_id": student["id"]}
    assert client.post(f"/courses/{course['id']}/enroll", json=embedded).status_code == 422


def test_deleting_student_or_course_removes_their_enrollments(client, make_student, make_course):
    s1 = make_student()
    s2 = make_student(email="s2@example.com")
    c1 = make_course()
    c2 = make_course(code="MAT201")
    for s in (s1, s2):
        for c in (c1, c2):
            assert client.post(f"/courses/{c['id']}/enroll", json={"student_id": s["id"]}).status_code == 201

    assert client.delete(f"/student/{s1['id']}").status_code == 204
    assert client.get(f"/courses/{c1['id']}/students").json() == [s2]

    assert client.delete(f"/courses/{c1['id']}").status_code == 204
    assert client.get(f"/student/{s2['id']}/courses").json() == [c2]
