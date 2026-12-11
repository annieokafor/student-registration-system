import re

import pytest
from sqlmodel import select

from config import settings
from models import Submission

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 200
GIF = b"GIF89a" + b"\x00" * 200
PDF = b"%PDF-1.7\n" + b"0" * 200
GENERATED = re.compile(r"^[0-9a-f]{32}\.(jpg|png|pdf)$")


def avatar(client, student_id, headers, data=JPEG, filename="me.jpg", content_type="image/jpeg"):
    return client.post(f"/student/{student_id}/profile_picture", headers=headers,
                       files={"profile_picture": (filename, data, content_type)})


def submit(client, course_id, student_id, headers, data=PDF, filename="essay.pdf"):
    return client.post(f"/courses/{course_id}/submit-assignment", headers=headers,
                       data={"student_id": str(student_id), "notes": "First draft"},
                       files={"document": (filename, data, "application/pdf")})


def files_in(directory):
    return sorted(p.name for p in directory.rglob("*") if p.is_file()) if directory.exists() else []


# ---------------------------------------------------------------- profile pictures

def test_student_uploads_own_picture_under_a_generated_name(client, upload_dir, student, student_headers):
    response = avatar(client, student["id"], student_headers, filename="../../evil.jpg")
    assert response.status_code == 201
    stored = response.json()["profile_picture"]
    assert GENERATED.match(stored) and stored.endswith(".jpg")
    assert (upload_dir / "avatars" / stored).read_bytes() == JPEG
    assert files_in(upload_dir) == [stored]   # nothing written anywhere else


def test_new_picture_replaces_and_deletes_the_old_one(client, upload_dir, student, student_headers):
    first = avatar(client, student["id"], student_headers).json()["profile_picture"]
    second = avatar(client, student["id"], student_headers, data=PNG, filename="me.png",
                    content_type="image/png").json()["profile_picture"]
    assert second.endswith(".png") and second != first
    assert files_in(upload_dir) == [second]


def test_same_file_name_from_two_students_does_not_collide(client, upload_dir, student, student_headers,
                                                           make_student, login):
    other = make_student(email="other@uni.edu")
    a = avatar(client, student["id"], student_headers, filename="photo.jpg").json()["profile_picture"]
    b = avatar(client, other["id"], login("other@uni.edu"), data=PNG, filename="photo.jpg").json()["profile_picture"]
    assert a != b
    assert (upload_dir / "avatars" / a).read_bytes() == JPEG
    assert (upload_dir / "avatars" / b).read_bytes() == PNG


@pytest.mark.parametrize("data, filename, content_type", [
    (GIF, "anim.gif", "image/gif"),
    (b"<script>alert(1)</script>", "fake.jpg", "image/jpeg"),   # the name and content type lie
    (PDF, "doc.png", "image/png"),
])
def test_picture_must_really_be_jpeg_or_png(client, upload_dir, student, student_headers, data, filename,
                                            content_type):
    response = avatar(client, student["id"], student_headers, data=data, filename=filename, content_type=content_type)
    assert response.status_code == 415
    assert files_in(upload_dir) == []


def test_picture_size_limit(client, upload_dir, student, student_headers, monkeypatch):
    monkeypatch.setattr(settings, "max_avatar_bytes", 1024)
    assert avatar(client, student["id"], student_headers, data=JPEG + b"\x00" * 1024).status_code == 413
    assert files_in(upload_dir) == []
    assert avatar(client, student["id"], student_headers, data=JPEG).status_code == 201


def test_empty_picture_is_rejected(client, student, student_headers):
    assert avatar(client, student["id"], student_headers, data=b"").status_code == 422


def test_picture_permissions(client, upload_dir, student, admin_headers, registrar_headers, make_student, login):
    other_headers = login(make_student(email="other@uni.edu")["email"])
    assert avatar(client, student["id"], {}).status_code == 401
    assert avatar(client, student["id"], other_headers).status_code == 403
    assert avatar(client, student["id"], registrar_headers).status_code == 403
    assert files_in(upload_dir) == []
    assert avatar(client, student["id"], admin_headers).status_code == 201
    assert avatar(client, 999, admin_headers).status_code == 404


# ---------------------------------------------------------------- assignments

@pytest.fixture
def enrolled_course(client, admin_headers, student, make_course):
    course = make_course()
    client.post(f"/courses/{course['id']}/enroll", json={"student_id": student["id"]}, headers=admin_headers)
    return course


def test_enrolled_student_submits_a_pdf(client, session, upload_dir, student, student_headers, enrolled_course):
    response = submit(client, enrolled_course["id"], student["id"], student_headers, filename="My Essay.pdf")
    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "My Essay.pdf" and body["notes"] == "First draft"
    assert "stored_filename" not in body

    submission = session.exec(select(Submission)).one()
    assert GENERATED.match(submission.stored_filename)
    assert (upload_dir / "assignments" / submission.stored_filename).read_bytes() == PDF


def test_two_submissions_keep_both_files(client, upload_dir, student, student_headers, enrolled_course):
    submit(client, enrolled_course["id"], student["id"], student_headers)
    submit(client, enrolled_course["id"], student["id"], student_headers)
    assert len(files_in(upload_dir / "assignments")) == 2


def test_assignment_must_be_a_pdf(client, upload_dir, student, student_headers, enrolled_course):
    response = submit(client, enrolled_course["id"], student["id"], student_headers, data=JPEG, filename="x.pdf")
    assert response.status_code == 415
    assert files_in(upload_dir) == []


def test_assignment_size_limit(client, upload_dir, student, student_headers, enrolled_course, monkeypatch):
    monkeypatch.setattr(settings, "max_assignment_bytes", 1024)
    response = submit(client, enrolled_course["id"], student["id"], student_headers, data=PDF + b"0" * 1024)
    assert response.status_code == 413
    assert files_in(upload_dir) == []


def test_assignment_permissions(client, upload_dir, student, admin_headers, registrar_headers, make_student,
                                login, enrolled_course):
    course_id = enrolled_course["id"]
    other_headers = login(make_student(email="other@uni.edu")["email"])
    assert submit(client, course_id, student["id"], {}).status_code == 401
    assert submit(client, course_id, student["id"], other_headers).status_code == 403
    assert submit(client, course_id, student["id"], registrar_headers).status_code == 403
    assert files_in(upload_dir) == []
    assert submit(client, course_id, student["id"], admin_headers).status_code == 201


def test_assignment_requires_enrollment_and_existing_course(client, upload_dir, student, student_headers,
                                                            make_course):
    course = make_course()
    assert submit(client, course["id"], student["id"], student_headers).status_code == 403
    assert submit(client, 999, student["id"], student_headers).status_code == 404
    assert files_in(upload_dir) == []


# ---------------------------------------------------------------- clean-up on delete

def test_deleting_a_student_deletes_their_files(client, upload_dir, admin_headers, student, student_headers,
                                                enrolled_course):
    avatar(client, student["id"], student_headers)
    submit(client, enrolled_course["id"], student["id"], student_headers)
    assert len(files_in(upload_dir)) == 2
    assert client.delete(f"/student/{student['id']}", headers=admin_headers).status_code == 204
    assert files_in(upload_dir) == []


def test_deleting_a_course_deletes_its_submissions(client, upload_dir, admin_headers, student, student_headers,
                                                   enrolled_course):
    avatar(client, student["id"], student_headers)
    submit(client, enrolled_course["id"], student["id"], student_headers)
    assert client.delete(f"/courses/{enrolled_course['id']}", headers=admin_headers).status_code == 204
    remaining = files_in(upload_dir)
    assert len(remaining) == 1 and remaining[0].endswith(".jpg")   # the avatar stays


# ---------------------------------------------------------------- viewing a profile picture

def test_student_downloads_own_picture(client, upload_dir, student, student_headers):
    avatar(client, student["id"], student_headers, data=PNG, filename="me.png", content_type="image/png")
    response = client.get(f"/student/{student['id']}/profile_picture", headers=student_headers)
    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["content-type"] == "image/png"
    # Private to the account: browsers and proxies must not keep a copy.
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_jpeg_picture_is_served_as_jpeg(client, upload_dir, student, student_headers):
    avatar(client, student["id"], student_headers)
    response = client.get(f"/student/{student['id']}/profile_picture", headers=student_headers)
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == JPEG


def test_picture_download_permissions(client, upload_dir, student, student_headers, admin_headers,
                                      registrar_headers, make_student, login):
    avatar(client, student["id"], student_headers)
    url = f"/student/{student['id']}/profile_picture"
    other_headers = login(make_student(email="other@uni.edu")["email"])
    assert client.get(url).status_code == 401
    assert client.get(url, headers=other_headers).status_code == 403
    assert client.get(url, headers=registrar_headers).status_code == 200
    assert client.get(url, headers=admin_headers).status_code == 200
    assert client.get("/student/999/profile_picture", headers=admin_headers).status_code == 404


def test_no_picture_is_404(client, upload_dir, student, student_headers):
    response = client.get(f"/student/{student['id']}/profile_picture", headers=student_headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "This student has no profile picture"


def test_missing_picture_file_is_404_not_500(client, upload_dir, student, student_headers):
    name = avatar(client, student["id"], student_headers).json()["profile_picture"]
    (upload_dir / "avatars" / name).unlink()
    assert client.get(f"/student/{student['id']}/profile_picture", headers=student_headers).status_code == 404
