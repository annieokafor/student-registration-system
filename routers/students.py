import secrets
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Cookie, File, HTTPException, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from config import settings
from database import SessionDep
from dependencies import AdminUser, CurrentUser, StaffUser, ensure_can_access_student, forbidden
from models import (
    STUDENT_SELF_EDITABLE, Course, CoursePublic, Enrollment, Student, StudentCreate,
    StudentPatch, StudentPublic, StudentUpdate, User, utcnow,
)
from routers.common import ensure_email_free, get_or_404, save
from schemas import Cookies, PreferencesResponse, Role, StudentOrderBy, StudentQuery
from email_service import send_email_change_email
from ratelimit import hit as rate_limit_hit
from security import create_email_token, hash_password
from uploads import ASSIGNMENTS, AVATARS, delete_upload, image_extension, read_limited, save_upload, upload_path

router = APIRouter(
    prefix="/student",
    tags=["Students"]
)

StudentID = Annotated[int, Path(gt=0, description="The student's ID", examples=[7])]


def ensure_student_may_change(user: User, student: Student, changes: dict) -> None:
    """Students may change only their name, age and email. Sending an admin-only field unchanged is allowed,
    so a student's PUT can repeat their current program, track and level."""
    if user.role != Role.STUDENT:
        return
    changed = {field for field, value in changes.items() if field not in STUDENT_SELF_EDITABLE
               and getattr(student, field) != value}
    if changed:
        raise forbidden(f"Students cannot change: {', '.join(sorted(changed))}")


def create_student_account(session: SessionDep, student_in: StudentCreate, verified: bool) -> Student:
    """Create a login account and its student profile. Shared by admin creation (verified=True) and
    self-registration (verified=False, a link is emailed). The role is always student: StudentCreate has no
    role field and rejects unknown fields."""
    ensure_email_free(session, student_in.email)
    user = User(
        email=student_in.email,
        hashed_password=hash_password(student_in.password),
        role=Role.STUDENT,
        email_verified_at=utcnow() if verified else None,
    )
    # Built directly (not model_validate): user_id is filled in from the linked account when it is saved.
    student = Student(**student_in.model_dump(exclude={"email", "password"}), user=user)
    return save(session, student, f"An account with email {student_in.email} already exists")


def request_email_change(session: SessionDep, user: User, email: str, background_tasks: BackgroundTasks) -> None:
    """A student's new email waits in pending_email until its link is clicked; the login email does not change
    yet, so a mistyped address cannot lock them out. Each request gets a new change_id, which replaces any
    earlier pending request and makes its links stop working."""
    ensure_email_free(session, email, exclude_user_id=user.id)
    # The same per-address limit as resending verification: stops a student using this to flood any inbox.
    rate_limit_hit("verification-email", email, settings.rate_limit_resend_email)
    change_id = secrets.token_urlsafe(16)
    user.pending_email = email
    user.pending_email_change_id = change_id
    session.add(user)
    background_tasks.add_task(send_email_change_email, email, create_email_token(user.id, email, change_id))


def apply_student_changes(session: SessionDep, student: Student, changes: dict, actor: User,
                          background_tasks: BackgroundTasks) -> StudentPublic:
    email = changes.pop("email", None)
    user = student.user
    if email is not None and email != user.email:
        if actor.role == Role.STUDENT:
            request_email_change(session, user, email, background_tasks)
        else:
            # An admin's change applies at once, counts as verified, and cancels any pending student request.
            ensure_email_free(session, email, exclude_user_id=user.id)
            user.email = email
            user.pending_email = None
            user.pending_email_change_id = None
            user.email_verified_at = user.email_verified_at or utcnow()
            session.add(user)
    student.sqlmodel_update(changes)
    student = save(session, student, f"An account with email {email} already exists")
    return StudentPublic.from_student(student)


# ---------------------------------------------------------------- CRUD

@router.post(
    "/",
    response_model=StudentPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a student and their login account on their behalf (admin only)")
def create_student(student_in: StudentCreate, _admin: AdminUser, session: SessionDep):
    """The account is verified straight away: the admin vouches for the email address."""
    return StudentPublic.from_student(create_student_account(session, student_in, verified=True))


@router.get(
    "/",
    response_model=list[StudentPublic],
    summary="List students, with optional filters and pagination (admin, registrar)")
def list_students(query: Annotated[StudentQuery, Query()], _staff: StaffUser, session: SessionDep):
    statement = select(Student).join(User).options(selectinload(Student.user))
    if query.name:
        statement = statement.where(col(Student.name).icontains(query.name))
    if query.email:
        statement = statement.where(User.email == query.email.lower())
    if query.age is not None:
        statement = statement.where(Student.age == query.age)
    if query.program:
        statement = statement.where(col(Student.program).icontains(query.program))
    if query.track:
        statement = statement.where(Student.track == query.track)
    if query.level:
        statement = statement.where(Student.level == query.level)

    order_column = {
        StudentOrderBy.CREATED_AT: Student.registration_date_time,
        StudentOrderBy.NAME: Student.name,
        StudentOrderBy.EMAIL: User.email,
    }[query.order_by]
    statement = statement.order_by(order_column, Student.id).offset(query.skip).limit(query.limit)
    return [StudentPublic.from_student(student) for student in session.exec(statement).all()]


# Static paths are declared before /{student_id} so they are matched first.

@router.get(
        "/preferences/",
        status_code=status.HTTP_200_OK,
        response_model=PreferencesResponse,
        response_model_exclude_none=True,
        description="This is all about client preferences",
        summary="Allows the client to get preferences",
        )
async def userpreferences(prefs: Annotated[Cookies, Cookie()]):
    return {
        "userpreferences": prefs.model_dump()
    }


@router.get("/{student_id}", response_model=StudentPublic, summary="Get one student (admin, registrar, or yourself)")
def read_student(student_id: StudentID, user: CurrentUser, session: SessionDep):
    ensure_can_access_student(user, student_id, Role.ADMIN, Role.REGISTRAR)
    return StudentPublic.from_student(get_or_404(session, Student, student_id))


@router.put("/{student_id}", response_model=StudentPublic,
            summary="Replace a student's details (admin, or yourself: name, age and email only)")
def replace_student(student_id: StudentID, student_in: StudentUpdate, user: CurrentUser, session: SessionDep,
                    background_tasks: BackgroundTasks):
    """A student's new email is not applied yet: it becomes `pending_email` and a confirmation link is sent to
    it. An admin's email change applies immediately."""
    ensure_can_access_student(user, student_id, Role.ADMIN)
    student = get_or_404(session, Student, student_id)
    changes = student_in.model_dump()
    ensure_student_may_change(user, student, changes)
    return apply_student_changes(session, student, changes, user, background_tasks)


@router.patch("/{student_id}", response_model=StudentPublic,
              summary="Change some of a student's details (admin, or yourself: name, age and email only)")
def update_student(student_id: StudentID, student_in: StudentPatch, user: CurrentUser, session: SessionDep,
                   background_tasks: BackgroundTasks):
    """A student's new email is not applied yet: it becomes `pending_email` and a confirmation link is sent to
    it. An admin's email change applies immediately."""
    ensure_can_access_student(user, student_id, Role.ADMIN)
    student = get_or_404(session, Student, student_id)
    changes = student_in.model_dump(exclude_unset=True)
    ensure_student_may_change(user, student, changes)
    return apply_student_changes(session, student, changes, user, background_tasks)


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Delete a student, their account, enrollments and files (admin only)")
def delete_student(student_id: StudentID, _admin: AdminUser, session: SessionDep):
    student = get_or_404(session, Student, student_id)
    avatar = student.profile_picture
    assignments = [submission.stored_filename for submission in student.submissions]
    session.delete(student.user)  # the database cascades to the student, enrollments and submissions
    session.commit()
    delete_upload(AVATARS, avatar)
    for filename in assignments:
        delete_upload(ASSIGNMENTS, filename)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{student_id}/courses", response_model=list[CoursePublic],
            summary="Courses a student is enrolled in (admin, registrar, or yourself)")
def list_student_courses(student_id: StudentID, user: CurrentUser, session: SessionDep):
    ensure_can_access_student(user, student_id, Role.ADMIN, Role.REGISTRAR)
    get_or_404(session, Student, student_id)
    statement = (
        select(Course)
        .join(Enrollment, col(Enrollment.course_id) == Course.id)
        .where(Enrollment.student_id == student_id)
        .order_by(Enrollment.enrolled_at, Course.id)
    )
    return session.exec(statement).all()


@router.post(
        "/{student_id}/profile_picture",
        response_model=StudentPublic,
        status_code=status.HTTP_201_CREATED,
        summary="Upload a profile picture: JPEG or PNG, up to 2 MB (admin, or yourself)",
        )
def upload_profile_picture(
    student_id: StudentID,
    profile_picture: Annotated[UploadFile, File()],
    user: CurrentUser,
    session: SessionDep,
):
    ensure_can_access_student(user, student_id, Role.ADMIN)
    student = get_or_404(session, Student, student_id)
    data = read_limited(profile_picture, settings.max_avatar_bytes)
    extension = image_extension(data)

    old_picture = student.profile_picture
    new_picture = save_upload(AVATARS, data, extension)
    student.profile_picture = new_picture
    try:
        student = save(session, student, "Could not save the profile picture")
    except Exception:
        delete_upload(AVATARS, new_picture)  # don't leave an orphan file if the database write fails
        raise
    delete_upload(AVATARS, old_picture)
    return StudentPublic.from_student(student)


_AVATAR_TYPES = {".jpg": "image/jpeg", ".png": "image/png"}


@router.get(
        "/{student_id}/profile_picture",
        response_class=FileResponse,
        summary="Download a student's profile picture (admin, registrar, or yourself)",
        responses={200: {"content": {"image/jpeg": {}, "image/png": {}}}},
        )
def get_profile_picture(student_id: StudentID, user: CurrentUser, session: SessionDep):
    ensure_can_access_student(user, student_id, Role.ADMIN, Role.REGISTRAR)
    student = get_or_404(session, Student, student_id)
    path = upload_path(AVATARS, student.profile_picture) if student.profile_picture else None
    if path is None or not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This student has no profile picture")
    return FileResponse(
        path,
        media_type=_AVATAR_TYPES.get(path.suffix, "application/octet-stream"),
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
