from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Body, File, Form, HTTPException, Path, Query, Response, UploadFile, status
from sqlalchemy import exists, func
from sqlalchemy import select as sa_select
from sqlalchemy.orm import selectinload
from sqlmodel import col, select

from config import settings
from database import SessionDep
from dependencies import CurrentUser, StaffUser, ensure_can_access_student, forbidden
from models import (
    Course, CourseCreate, CoursePatch, CoursePublic, CourseUpdate,
    Enrollment, EnrollmentCreate, EnrollmentPublic, Student, StudentPublic,
    Submission, SubmissionPublic,
)
from routers.common import conflict, get_or_404, save
from schemas import CourseOrderBy, CourseQuery, Role
from uploads import ASSIGNMENTS, delete_upload, ensure_pdf, read_limited, save_upload

router = APIRouter(
    prefix="/courses",
    tags=["Courses"]
)

CourseID = Annotated[int, Path(gt=0, description="The course's ID")]


def ensure_code_free(session: SessionDep, code: str, exclude_id: int | None = None) -> None:
    statement = select(Course.id).where(Course.code == code)
    if exclude_id is not None:
        statement = statement.where(Course.id != exclude_id)
    if session.exec(statement).first() is not None:
        raise conflict(f"A course with code {code} already exists")


# ---------------------------------------------------------------- CRUD

@router.post(
        "/",
        response_model=CoursePublic,
        status_code=status.HTTP_201_CREATED,
        summary="Create a new course (admin, registrar)"
        )
def create_course(course_in: CourseCreate, _staff: StaffUser, session: SessionDep):
    ensure_code_free(session, course_in.code)
    course = Course.model_validate(course_in)
    return save(session, course, f"A course with code {course_in.code} already exists")


@router.get(
        "/",
        response_model=list[CoursePublic],
        summary="List courses, with optional filters and pagination (public)"
        )
def list_courses(query: Annotated[CourseQuery, Query()], session: SessionDep):
    statement = select(Course)
    if query.name:
        statement = statement.where(col(Course.name).icontains(query.name))
    if query.lecturer:
        statement = statement.where(col(Course.lecturer).icontains(query.lecturer))
    if query.code:
        statement = statement.where(Course.code == query.code)
    if query.credits is not None:
        statement = statement.where(Course.credits == query.credits)
    if query.tag:
        # tags is a JSON array; json_each turns it into rows so we can match any requested tag.
        tag_rows = func.json_each(Course.tags).table_valued("value")
        statement = statement.where(
            exists(sa_select(1).select_from(tag_rows).where(tag_rows.c.value.in_(query.tag)))
        )

    order_column = {
        CourseOrderBy.CREATED_AT: Course.id,
        CourseOrderBy.NAME: Course.name,
        CourseOrderBy.CODE: Course.code,
    }[query.order_by]
    statement = statement.order_by(order_column, Course.id).offset(query.skip).limit(query.limit)
    return session.exec(statement).all()


@router.post(
        "/timetable/",
        status_code=status.HTTP_201_CREATED,
        summary="Create new course timetable (admin, registrar)"
        )
async def course_timetable(
    _staff: StaffUser,
    courseInfo: CourseCreate,
    startTime: Annotated[datetime, Body()],
    endTime: Annotated[datetime, Body()],
    duration: timedelta,
    day: str = Query(description="day of the week", max_length=20)
):
    return {
        "courseInfo": courseInfo,
        "StartTime": startTime,
        "EndTime": endTime,
        "Duration": duration,
        "DayOftheWeek": day
    }


@router.get("/{course_id}", response_model=CoursePublic, summary="Get one course (public)")
def read_course(course_id: CourseID, session: SessionDep):
    return get_or_404(session, Course, course_id)


@router.put("/{course_id}", response_model=CoursePublic, summary="Replace a course's details (admin, registrar)")
def replace_course(course_id: CourseID, course_in: CourseUpdate, _staff: StaffUser, session: SessionDep):
    course = get_or_404(session, Course, course_id)
    ensure_code_free(session, course_in.code, exclude_id=course_id)
    course.sqlmodel_update(course_in.model_dump())
    return save(session, course, f"A course with code {course_in.code} already exists")


@router.patch("/{course_id}", response_model=CoursePublic, summary="Change some of a course's details (admin, registrar)")
def update_course(course_id: CourseID, course_in: CoursePatch, _staff: StaffUser, session: SessionDep):
    course = get_or_404(session, Course, course_id)
    changes = course_in.model_dump(exclude_unset=True)
    if "code" in changes:
        ensure_code_free(session, changes["code"], exclude_id=course_id)
    course.sqlmodel_update(changes)
    return save(session, course, f"A course with code {changes.get('code')} already exists")


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a course, its enrollments and submissions (admin, registrar)")
def delete_course(course_id: CourseID, _staff: StaffUser, session: SessionDep):
    course = get_or_404(session, Course, course_id)
    assignments = [submission.stored_filename for submission in course.submissions]
    session.delete(course)
    session.commit()
    for filename in assignments:
        delete_upload(ASSIGNMENTS, filename)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- enrollment

@router.post(
        "/{course_id}/enroll",
        response_model=EnrollmentPublic,
        status_code=status.HTTP_201_CREATED,
        summary="Enroll a student in a course (admin, registrar, or a student enrolling themselves)"
        )
def enroll_student(course_id: CourseID, enrollment_in: EnrollmentCreate, user: CurrentUser, session: SessionDep):
    ensure_can_access_student(user, enrollment_in.student_id, Role.ADMIN, Role.REGISTRAR)
    get_or_404(session, Course, course_id)
    get_or_404(session, Student, enrollment_in.student_id)
    duplicate = f"Student {enrollment_in.student_id} is already enrolled in course {course_id}"
    already = session.exec(
        select(Enrollment.id).where(
            Enrollment.course_id == course_id, Enrollment.student_id == enrollment_in.student_id
        )
    ).first()
    if already is not None:
        raise conflict(duplicate)
    enrollment = Enrollment.model_validate(enrollment_in, update={"course_id": course_id})
    return save(session, enrollment, duplicate)


@router.get("/{course_id}/students", response_model=list[StudentPublic], summary="Students enrolled in a course (admin, registrar)")
def list_course_students(course_id: CourseID, _staff: StaffUser, session: SessionDep):
    get_or_404(session, Course, course_id)
    statement = (
        select(Student)
        .join(Enrollment, col(Enrollment.student_id) == Student.id)
        .where(Enrollment.course_id == course_id)
        .order_by(Enrollment.enrolled_at, Student.id)
        .options(selectinload(Student.user))
    )
    return [StudentPublic.from_student(student) for student in session.exec(statement).all()]


@router.delete(
        "/{course_id}/enroll/{student_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        summary="Remove a student from a course (admin, registrar, or a student removing themselves)"
        )
def unenroll_student(
    course_id: CourseID,
    student_id: Annotated[int, Path(gt=0)],
    user: CurrentUser,
    session: SessionDep,
):
    ensure_can_access_student(user, student_id, Role.ADMIN, Role.REGISTRAR)
    enrollment = session.exec(
        select(Enrollment).where(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
    ).first()
    if enrollment is None:
        get_or_404(session, Course, course_id)
        get_or_404(session, Student, student_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student {student_id} is not enrolled in course {course_id}",
        )
    session.delete(enrollment)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
        "/{course_id}/submit-assignment",
        response_model=SubmissionPublic,
        status_code=status.HTTP_201_CREATED,
        summary="Submit an assignment PDF, up to 10 MB (the enrolled student themselves, or an admin)"
        )
def submit_assignment(
    course_id: CourseID,
    student_id: Annotated[int, Form(gt=0)],
    notes: Annotated[str, Form(max_length=2000)],
    document: Annotated[UploadFile, File()],
    user: CurrentUser,
    session: SessionDep,
):
    ensure_can_access_student(user, student_id, Role.ADMIN)
    get_or_404(session, Course, course_id)
    get_or_404(session, Student, student_id)
    enrolled = session.exec(
        select(Enrollment.id).where(Enrollment.course_id == course_id, Enrollment.student_id == student_id)
    ).first()
    if enrolled is None:
        raise forbidden(f"Student {student_id} is not enrolled in course {course_id}")

    data = read_limited(document, settings.max_assignment_bytes)
    ensure_pdf(data)
    stored = save_upload(ASSIGNMENTS, data, ".pdf")
    submission = Submission(
        student_id=student_id,
        course_id=course_id,
        stored_filename=stored,
        original_filename=(document.filename or "assignment.pdf")[:255],
        notes=notes,
    )
    try:
        return save(session, submission, "Could not save the submission")
    except Exception:
        delete_upload(ASSIGNMENTS, stored)
        raise
