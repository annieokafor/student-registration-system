import pytest
from sqlalchemy.exc import IntegrityError

from models import Enrollment


def test_enroll_list_and_unenroll(client, registrar_headers, student, make_course):
    course = make_course()

    response = client.post(f"/courses/{course['id']}/enroll", headers=registrar_headers,
                           json={"student_id": student["id"], "semester": 1})
    assert response.status_code == 201
    enrollment = response.json()
    assert enrollment["student_id"] == student["id"]
    assert enrollment["course_id"] == course["id"]
    assert enrollment["semester"] == 1 and enrollment["active"] is True

    assert client.get(f"/courses/{course['id']}/students", headers=registrar_headers).json() == [student]
    assert client.get(f"/student/{student['id']}/courses", headers=registrar_headers).json() == [course]

    url = f"/courses/{course['id']}/enroll/{student['id']}"
    assert client.delete(url, headers=registrar_headers).status_code == 204
    assert client.get(f"/courses/{course['id']}/students", headers=registrar_headers).json() == []
    assert client.delete(url, headers=registrar_headers).status_code == 404


def test_student_enrolls_and_unenrolls_themselves(client, student, student_headers, make_course):
    course = make_course()
    response = client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"]},
                           headers=student_headers)
    assert response.status_code == 201
    assert client.get(f"/student/{student['id']}/courses", headers=student_headers).json() == [course]
    assert client.delete(f"/courses/{course['id']}/enroll/{student['id']}", headers=student_headers).status_code == 204
    assert client.get(f"/student/{student['id']}/courses", headers=student_headers).json() == []


def test_student_cannot_enroll_or_unenroll_others(client, registrar_headers, student_headers, make_student,
                                                   make_course):
    course = make_course()
    other = make_student(email="other@uni.edu")
    assert client.post(f"/courses/{course['id']}/enroll", json={"student_id": other["id"]},
                       headers=student_headers).status_code == 403
    client.post(f"/courses/{course['id']}/enroll", json={"student_id": other["id"]}, headers=registrar_headers)
    assert client.delete(f"/courses/{course['id']}/enroll/{other['id']}", headers=student_headers).status_code == 403


def test_semester_defaults_to_2(client, registrar_headers, student, make_course):
    course = make_course()
    response = client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"]},
                           headers=registrar_headers)
    assert response.status_code == 201
    assert response.json()["semester"] == 2


@pytest.mark.parametrize("semester", [0, 3, -1, "1", "One", True, 1.0, 1.5, None])
def test_semester_must_be_integer_1_or_2(client, registrar_headers, student, make_course, semester):
    course = make_course()
    response = client.post(f"/courses/{course['id']}/enroll", headers=registrar_headers,
                           json={"student_id": student["id"], "semester": semester})
    assert response.status_code == 422, response.text


def test_database_rejects_invalid_semester(session, student, make_course):
    # The CHECK constraint guards the table even if a row bypasses the API models.
    course = make_course()
    session.add(Enrollment(student_id=student["id"], course_id=course["id"], semester=3))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_duplicate_enrollment_is_409(client, registrar_headers, student, make_course):
    course = make_course()
    body = {"student_id": student["id"]}
    assert client.post(f"/courses/{course['id']}/enroll", json=body, headers=registrar_headers).status_code == 201
    assert client.post(f"/courses/{course['id']}/enroll", json=body, headers=registrar_headers).status_code == 409


def test_enroll_missing_records_is_404(client, registrar_headers, student, make_course):
    course = make_course()
    h = registrar_headers
    assert client.post("/courses/999/enroll", json={"student_id": student["id"]}, headers=h).status_code == 404
    assert client.post(f"/courses/{course['id']}/enroll", json={"student_id": 999}, headers=h).status_code == 404
    assert client.get("/courses/999/students", headers=h).status_code == 404
    assert client.get("/student/999/courses", headers=h).status_code == 404
    assert client.delete(f"/courses/999/enroll/{student['id']}", headers=h).status_code == 404


def test_enroll_body_takes_ids_not_embedded_objects(client, registrar_headers, student, make_course):
    course = make_course()
    embedded = {"student": student, "student_id": student["id"]}
    assert client.post(f"/courses/{course['id']}/enroll", json=embedded, headers=registrar_headers).status_code == 422


def test_deleting_student_or_course_removes_their_enrollments(client, admin_headers, make_student, make_course):
    s1 = make_student()
    s2 = make_student(email="s2@example.com")
    c1 = make_course()
    c2 = make_course(code="MAT201")
    for s in (s1, s2):
        for c in (c1, c2):
            assert client.post(f"/courses/{c['id']}/enroll", json={"student_id": s["id"]},
                               headers=admin_headers).status_code == 201

    assert client.delete(f"/student/{s1['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/courses/{c1['id']}/students", headers=admin_headers).json() == [s2]

    assert client.delete(f"/courses/{c1['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"/student/{s2['id']}/courses", headers=admin_headers).json() == [c2]
