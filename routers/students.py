import secrets
from typing import Annotated

from fastapi import APIRouter, Cookie, File, Form, Header, HTTPException, Path, Query, Response, UploadFile, status
from sqlmodel import col, select

from config import settings
from database import SessionDep
from models import Course, CoursePublic, Enrollment, Student, StudentCreate, StudentPatch, StudentPublic, StudentUpdate
from routers.common import conflict, get_or_404, save
from schemas import Cookies, LoginResponse, PreferencesResponse, StudentOrderBy, StudentQuery
from security import hash_password

router = APIRouter(
    prefix="/student",
    tags=["Students"]
)

StudentID = Annotated[int, Path(gt=0, description="The student's ID", examples=[7])]


def ensure_email_free(session: SessionDep, email: str, exclude_id: int | None = None) -> None:
    statement = select(Student.id).where(Student.email == email)
    if exclude_id is not None:
        statement = statement.where(Student.id != exclude_id)
    if session.exec(statement).first() is not None:
        raise conflict(f"A student with email {email} already exists")


# ---------------------------------------------------------------- CRUD

@router.post(
    "/",
    response_model=StudentPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new student")
def create_student(student_in: StudentCreate, session: SessionDep):
    ensure_email_free(session, student_in.email)
    student = Student.model_validate(
        student_in.model_dump(exclude={"password"}),
        update={"hashed_password": hash_password(student_in.password)},
    )
    return save(session, student, f"A student with email {student_in.email} already exists")


@router.get(
    "/",
    response_model=list[StudentPublic],
    summary="List students, with optional filters and pagination")
def list_students(query: Annotated[StudentQuery, Query()], session: SessionDep):
    statement = select(Student)
    if query.name:
        statement = statement.where(col(Student.name).icontains(query.name))
    if query.email:
        statement = statement.where(Student.email == query.email.lower())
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
        StudentOrderBy.EMAIL: Student.email,
    }[query.order_by]
    statement = statement.order_by(order_column, Student.id).offset(query.skip).limit(query.limit)
    return session.exec(statement).all()


# Static paths are declared before /{student_id} so they are matched first.

@router.post(
        "/login/",
        status_code=status.HTTP_200_OK,
        response_model=LoginResponse,
        response_model_exclude_none=True,
        description="This part allows you login or access your identity",
        summary="Allows client to login",
        include_in_schema=True,
        deprecated=False
        )
async def login(
    username:Annotated[str,Form()],
    password:Annotated[str,Form()]
):
    return{
        "username":username,
        "status":"authenticated"
    }

@router.get(
        "/preferences/",
        status_code=status.HTTP_200_OK,
        response_model=PreferencesResponse,
        response_model_exclude_none=True,
        description="This is all about client preferences",
        summary="Allows the client to get preferences",
        include_in_schema=True,
        deprecated=False
        )
async def userpreferences(prefs:Annotated[Cookies,Cookie()]):
    return{
        "userpreferences":prefs.model_dump()
    }

@router.get("/verify-header/")
async def verify_header(x_app_secret_key: Annotated[str | None, Header()] = None):
    if x_app_secret_key is None or not secrets.compare_digest(x_app_secret_key, settings.app_secret_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorised access!"
        )
    return {"message": "Request sent!"}

@router.get("/register/")
async def register_student(session_id:Annotated[str|None,Cookie()]=None):
    browser_cookies=["abed1234","hnbv456"]
    if session_id not in browser_cookies:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Registration Invalid or Session Expired"
        )
    return{"message":"You are registered!"}


@router.get("/{student_id}", response_model=StudentPublic, summary="Get one student")
def read_student(student_id: StudentID, session: SessionDep):
    return get_or_404(session, Student, student_id)


@router.put("/{student_id}", response_model=StudentPublic, summary="Replace a student's details")
def replace_student(student_id: StudentID, student_in: StudentUpdate, session: SessionDep):
    student = get_or_404(session, Student, student_id)
    ensure_email_free(session, student_in.email, exclude_id=student_id)
    student.sqlmodel_update(student_in.model_dump())
    return save(session, student, f"A student with email {student_in.email} already exists")


@router.patch("/{student_id}", response_model=StudentPublic, summary="Change some of a student's details")
def update_student(student_id: StudentID, student_in: StudentPatch, session: SessionDep):
    student = get_or_404(session, Student, student_id)
    changes = student_in.model_dump(exclude_unset=True)
    if "email" in changes:
        ensure_email_free(session, changes["email"], exclude_id=student_id)
    student.sqlmodel_update(changes)
    return save(session, student, f"A student with email {changes.get('email')} already exists")


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a student and their enrollments")
def delete_student(student_id: StudentID, session: SessionDep):
    student = get_or_404(session, Student, student_id)
    session.delete(student)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{student_id}/courses", response_model=list[CoursePublic], summary="Courses a student is enrolled in")
def list_student_courses(student_id: StudentID, session: SessionDep):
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
        status_code=status.HTTP_201_CREATED,
        response_model_exclude_none=True,
        description="create your profile picture",
        summary="Allows client to have an avatar",
        include_in_schema=True,
        deprecated=False
        )
async def upload_and_save_avatar(
    student_id: int,
    profile_picture: Annotated[UploadFile, File()]
):
    contents = await profile_picture.read()
    student_profile_picture= f"student_profile_picture{student_id}.jpg"

    #Write the contents to a file on your computer ("wb" = Write Binary)
    with open(student_profile_picture, "wb") as f:
        f.write(contents)

    return {
        "message": "File saved successfully!",
        "saved_as": student_profile_picture
    }
