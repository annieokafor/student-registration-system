"""Who may call what: every protected endpoint, as an anonymous caller, a student, a registrar and an admin.

401 = not logged in (or bad token); 403 = logged in, but not allowed.
"""
from dataclasses import dataclass

import pytest

from models import Course, Enrollment
from schemas import Role
from tests.conftest import STUDENT, bearer, create_student, create_user

NEW_COURSE = {"name": "Optics", "code": "PHY301", "lecturer": "Dr. Lens", "credits": 3, "tags": []}
NEW_STUDENT = {**STUDENT, "email": "new.student@uni.edu"}
FULL_PROFILE = {"name": "Ama Owner", "age": 21, "program": "Physics", "email": "ama@uni.edu",
                "track": "Biophotonics", "level": "200"}


@dataclass
class World:
    ids: dict[str, int]
    headers: dict[str, dict[str, str]]


@pytest.fixture
def world(session):
    """'me' is the logged-in student, 'other' a second student. Both are enrolled in course c2."""
    admin = create_user(session, "admin@uni.edu", Role.ADMIN)
    registrar = create_user(session, "registrar@uni.edu", Role.REGISTRAR)
    other_registrar = create_user(session, "registrar2@uni.edu", Role.REGISTRAR)
    me = create_student(session, "ama@uni.edu", name="Ama Owner", age=21, program="Physics",
                        track="Biophotonics", level="200")
    other = create_student(session, "kofi@uni.edu")
    course = Course(name="Mechanics", code="PHY101", lecturer="Dr. Mensah", credits=3, tags=[])
    course2 = Course(name="Calculus", code="MAT201", lecturer="Dr. Boateng", credits=2, tags=[])
    session.add_all([course, course2])
    session.commit()
    session.add_all([Enrollment(student_id=me.id, course_id=course2.id),
                     Enrollment(student_id=other.id, course_id=course2.id)])
    session.commit()
    return World(
        ids={"me": me.id, "other": other.id, "c": course.id, "c2": course2.id, "reg2": other_registrar.id},
        headers={"anon": {}, "student": bearer(me.user_id), "registrar": bearer(registrar.id),
                 "admin": bearer(admin.id)},
    )


# (name, method, path, json body, {role: expected status})
CASES = [
    # courses: reading is public, changes are for staff
    ("list courses", "GET", "/courses/", None, dict(anon=200, student=200, registrar=200, admin=200)),
    ("read course", "GET", "/courses/{c}", None, dict(anon=200, student=200, registrar=200, admin=200)),
    ("create course", "POST", "/courses/", NEW_COURSE, dict(anon=401, student=403, registrar=201, admin=201)),
    ("replace course", "PUT", "/courses/{c}", NEW_COURSE, dict(anon=401, student=403, registrar=200, admin=200)),
    ("patch course", "PATCH", "/courses/{c}", {"credits": 1}, dict(anon=401, student=403, registrar=200, admin=200)),
    ("delete course", "DELETE", "/courses/{c}", None, dict(anon=401, student=403, registrar=204, admin=204)),
    ("timetable", "POST", "/courses/timetable/?duration=PT1H&day=Monday",
     {"courseInfo": NEW_COURSE, "startTime": "2026-01-05T08:00:00", "endTime": "2026-01-05T09:00:00"},
     dict(anon=401, student=403, registrar=201, admin=201)),
    ("course roster", "GET", "/courses/{c2}/students", None, dict(anon=401, student=403, registrar=200, admin=200)),

    # enrollment: staff for anyone, a student only for themselves
    ("enroll myself", "POST", "/courses/{c}/enroll", {"student_id": "{me}"},
     dict(anon=401, student=201, registrar=201, admin=201)),
    ("enroll someone else", "POST", "/courses/{c}/enroll", {"student_id": "{other}"},
     dict(anon=401, student=403, registrar=201, admin=201)),
    ("unenroll myself", "DELETE", "/courses/{c2}/enroll/{me}", None,
     dict(anon=401, student=204, registrar=204, admin=204)),
    ("unenroll someone else", "DELETE", "/courses/{c2}/enroll/{other}", None,
     dict(anon=401, student=403, registrar=204, admin=204)),

    # students
    ("create student", "POST", "/student/", NEW_STUDENT, dict(anon=401, student=403, registrar=403, admin=201)),
    ("list students", "GET", "/student/", None, dict(anon=401, student=403, registrar=200, admin=200)),
    ("read my profile", "GET", "/student/{me}", None, dict(anon=401, student=200, registrar=200, admin=200)),
    ("read another profile", "GET", "/student/{other}", None, dict(anon=401, student=403, registrar=200, admin=200)),
    ("read a missing profile", "GET", "/student/9999", None, dict(anon=401, student=403, registrar=404, admin=404)),
    ("my courses", "GET", "/student/{me}/courses", None, dict(anon=401, student=200, registrar=200, admin=200)),
    ("another's courses", "GET", "/student/{other}/courses", None,
     dict(anon=401, student=403, registrar=200, admin=200)),
    ("patch my profile", "PATCH", "/student/{me}", {"age": 30}, dict(anon=401, student=200, registrar=403, admin=200)),
    ("patch another profile", "PATCH", "/student/{other}", {"age": 30},
     dict(anon=401, student=403, registrar=403, admin=200)),
    ("replace my profile", "PUT", "/student/{me}", FULL_PROFILE,
     dict(anon=401, student=200, registrar=403, admin=200)),
    ("replace another profile", "PUT", "/student/{other}", {**FULL_PROFILE, "email": "kofi@uni.edu"},
     dict(anon=401, student=403, registrar=403, admin=200)),
    ("delete a student", "DELETE", "/student/{other}", None, dict(anon=401, student=403, registrar=403, admin=204)),
    ("delete myself", "DELETE", "/student/{me}", None, dict(anon=401, student=403, registrar=403, admin=204)),

    # accounts
    ("who am I", "GET", "/users/me", None, dict(anon=401, student=200, registrar=200, admin=200)),
    ("list accounts", "GET", "/users/", None, dict(anon=401, student=403, registrar=403, admin=200)),
    ("create staff", "POST", "/users/", {"email": "new.staff@uni.edu", "password": "long-enough-pw", "role": "registrar"},
     dict(anon=401, student=403, registrar=403, admin=201)),
    ("change an account", "PATCH", "/users/{reg2}", {"is_active": False},
     dict(anon=401, student=403, registrar=403, admin=200)),
]


def fill(value, ids):
    if isinstance(value, str):
        filled = value.format(**ids)
        return int(filled) if value.startswith("{") and filled.isdigit() else filled
    if isinstance(value, dict):
        return {key: fill(item, ids) for key, item in value.items()}
    return value


@pytest.mark.parametrize("role", ["anon", "student", "registrar", "admin"])
@pytest.mark.parametrize("name, method, path, body, expected", CASES, ids=[case[0] for case in CASES])
def test_permission_matrix(client, world, role, name, method, path, body, expected):
    response = client.request(
        method,
        fill(path, world.ids),
        json=fill(body, world.ids),
        headers=world.headers[role],
    )
    assert response.status_code == expected[role], f"{role} {name}: {response.status_code} {response.text}"
    if response.status_code == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_every_data_changing_route_requires_login(client):
    """Guards against a new POST/PUT/PATCH/DELETE route being added without auth."""
    open_by_design = {("POST", "/token"), ("POST", "/auth/register"), ("POST", "/auth/resend-verification")}
    paths = client.get("/openapi.json").json()["paths"]
    unprotected = [
        (method.upper(), path)
        for path, operations in paths.items()
        for method, operation in operations.items()
        if method in {"post", "put", "patch", "delete"} and not operation.get("security")
        and (method.upper(), path) not in open_by_design
    ]
    assert unprotected == []
