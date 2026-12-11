from datetime import datetime, timedelta, timezone
from typing import Optional

from pydantic import ConfigDict, EmailStr, computed_field, field_validator, model_validator
from sqlalchemy import JSON, CheckConstraint, Column, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from schemas import AcademicLevel, ProgramTrack, Role


COURSE_CODE_PATTERN = r"^[A-Z]{3}[0-9]{3}$"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_email(value: str | None) -> str | None:
    # Store emails lower-case so "Annie@x.com" and "annie@x.com" count as the same address.
    return value.lower() if value is not None else value


def normalize_tags(tags: list[str] | None) -> list[str] | None:
    """Strip, lower-case and de-duplicate tags, keeping first-seen order; blank tags are dropped."""
    if tags is None:
        return None
    cleaned = (tag.strip().lower() for tag in tags)
    return list(dict.fromkeys(tag for tag in cleaned if tag))


class PatchModel(SQLModel):
    """Base for PATCH bodies: fields may be left out, but not set to null."""
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def reject_nulls(cls, data):
        if isinstance(data, dict):
            nulls = sorted(key for key, value in data.items() if value is None)
            if nulls:
                raise ValueError(f"these fields cannot be null: {', '.join(nulls)}")
        return data


# ---------------------------------------------------------------- enrollment (link table)

class Enrollment(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", name="uq_enrollment_student_course"),
        CheckConstraint("semester IN (1, 2)", name="ck_enrollment_semester"),
    )

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="student.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE", index=True)
    semester: int = Field(default=2, ge=1, le=2)
    active: bool = True
    enrolled_at: datetime = Field(default_factory=utcnow)

    student: "Student" = Relationship(back_populates="enrollments")
    course: "Course" = Relationship(back_populates="enrollments")


class EnrollmentCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(gt=0)
    # strict: only the JSON integers 1 or 2; "1", true and 1.0 are rejected.
    semester: int = Field(default=2, ge=1, le=2, description="Semester 1 or 2",
                          schema_extra={"strict": True, "examples": [1]})
    active: bool = True


class EnrollmentPublic(SQLModel):
    id: int
    student_id: int
    course_id: int
    semester: int
    active: bool
    enrolled_at: datetime


# ---------------------------------------------------------------- users (login accounts)

class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(max_length=70, unique=True, index=True)
    hashed_password: str
    role: Role
    is_active: bool = True
    created_at: datetime = Field(default_factory=utcnow)
    email_verified_at: datetime | None = None
    # A student's requested new email, waiting for its confirmation link to be clicked. Until then `email`
    # stays the login email. pending_email_change_id ties each link to one request, so older links stop working.
    pending_email: str | None = Field(default=None, max_length=70)
    pending_email_change_id: str | None = Field(default=None, max_length=64)

    @property
    def is_verified(self) -> bool:
        return self.email_verified_at is not None

    student: Optional["Student"] = Relationship(
        back_populates="user",
        cascade_delete=True,
        passive_deletes=True,
        sa_relationship_kwargs={"uselist": False},
    )


class UserPublic(SQLModel):
    id: int
    email: str
    role: Role
    is_active: bool
    email_verified: bool
    pending_email: str | None = None
    created_at: datetime
    student_id: int | None = None

    @classmethod
    def from_user(cls, user: User) -> "UserPublic":
        return cls.model_validate(user, update={
            "student_id": user.student.id if user.student else None,
            "email_verified": user.is_verified,
        })


class StaffCreate(SQLModel):
    """Admin creates admin or registrar accounts. Student accounts are created with POST /student/."""
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=70)
    password: str = Field(min_length=8, max_length=128)
    role: Role

    _lower_email = field_validator("email")(_normalize_email)

    @field_validator("role")
    @classmethod
    def staff_roles_only(cls, role: Role) -> Role:
        if role == Role.STUDENT:
            raise ValueError("create student accounts with POST /student/, which also creates their profile")
        return role


class UserAdminPatch(PatchModel):
    role: Role | None = None
    is_active: bool | None = None


class PasswordChange(SQLModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class ResendVerification(SQLModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=70)

    _lower_email = field_validator("email")(_normalize_email)


class Message(SQLModel):
    message: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")


# ---------------------------------------------------------------- students

# Students may change these about themselves; everything else is admin-only.
STUDENT_SELF_EDITABLE = frozenset({"name", "age", "email"})


class StudentProfile(SQLModel):
    name: str = Field(min_length=3, max_length=50)
    age: int = Field(gt=0, lt=120)
    program: str = Field(max_length=100, description="The program offered by the student")
    track: ProgramTrack
    level: AcademicLevel = AcademicLevel.YEAR_300


class Student(StudentProfile, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", unique=True, index=True)
    registration_date_time: datetime = Field(default_factory=utcnow)
    profile_picture: str | None = Field(default=None, max_length=64, description="Stored file name in uploads/avatars")

    user: User = Relationship(back_populates="student")
    enrollments: list[Enrollment] = Relationship(
        back_populates="student", cascade_delete=True, passive_deletes=True
    )
    submissions: list["Submission"] = Relationship(
        back_populates="student", cascade_delete=True, passive_deletes=True
    )


class StudentCreate(StudentProfile):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{
                "name": "Anthonia Okafor",
                "age": 20,
                "program": "Physics",
                "email": "annie54@gmail.com",
                "password": "a-strong-password",
                "track": "Computational Physics",
                "level": "300",
            }]
        },
    )
    email: EmailStr = Field(max_length=70)
    password: str = Field(min_length=8, max_length=128)

    _lower_email = field_validator("email")(_normalize_email)


class StudentUpdate(StudentProfile):
    """PUT: every field is required. Students may only change name, age and email;
    program, track and level must be sent unchanged. The password is changed at /users/me/password."""
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=70)
    level: AcademicLevel

    _lower_email = field_validator("email")(_normalize_email)


class StudentPatch(PatchModel):
    """PATCH: send only the fields you want to change. Students may only change name, age and email."""

    name: str | None = Field(default=None, min_length=3, max_length=50)
    age: int | None = Field(default=None, gt=0, lt=120)
    program: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = Field(default=None, max_length=70)
    track: ProgramTrack | None = None
    level: AcademicLevel | None = None

    _lower_email = field_validator("email")(_normalize_email)


class StudentPublic(StudentProfile):
    id: int
    email: str
    pending_email: str | None = Field(default=None, description="Requested new email, waiting for confirmation")
    registration_date_time: datetime
    profile_picture: str | None = None

    @classmethod
    def from_student(cls, student: Student) -> "StudentPublic":
        return cls.model_validate(
            student, update={"email": student.user.email, "pending_email": student.user.pending_email}
        )


# ---------------------------------------------------------------- assignment submissions

class Submission(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="student.id", ondelete="CASCADE", index=True)
    course_id: int = Field(foreign_key="course.id", ondelete="CASCADE", index=True)
    stored_filename: str = Field(max_length=64, unique=True, description="Generated name in uploads/assignments")
    original_filename: str = Field(max_length=255)
    notes: str = Field(default="", max_length=2000)
    submitted_at: datetime = Field(default_factory=utcnow)

    student: "Student" = Relationship(back_populates="submissions")
    course: "Course" = Relationship(back_populates="submissions")


class SubmissionPublic(SQLModel):
    id: int
    student_id: int
    course_id: int
    original_filename: str
    notes: str
    submitted_at: datetime


# ---------------------------------------------------------------- courses

class CourseBase(SQLModel):
    name: str = Field(max_length=70, description="Name of the course",
                      schema_extra={"examples": ["Introduction to python programming"]})
    code: str = Field(max_length=15, schema_extra={"pattern": COURSE_CODE_PATTERN, "examples": ["PHY262"]})
    lecturer: str = Field(max_length=50, description="Lecturer to teach the course",
                          schema_extra={"examples": ["Dr.Akyana"]})
    credits: int = Field(gt=0, le=3, schema_extra={"examples": [2]})
    tags: list[str] = Field(default_factory=list, description="Labels for the course",
                            schema_extra={"examples": [["python"]]})

    _normalize_tags = field_validator("tags")(normalize_tags)


class Course(CourseBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(max_length=15, unique=True, index=True)
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))

    enrollments: list[Enrollment] = Relationship(
        back_populates="course", cascade_delete=True, passive_deletes=True
    )
    submissions: list[Submission] = Relationship(
        back_populates="course", cascade_delete=True, passive_deletes=True
    )


class CourseCreate(CourseBase):
    model_config = ConfigDict(extra="forbid")


class CourseUpdate(CourseBase):
    """PUT: every field is required."""
    model_config = ConfigDict(extra="forbid")

    tags: list[str]


class CoursePatch(PatchModel):
    """PATCH: send only the fields you want to change."""

    name: str | None = Field(default=None, max_length=70)
    code: str | None = Field(default=None, max_length=15, schema_extra={"pattern": COURSE_CODE_PATTERN})
    lecturer: str | None = Field(default=None, max_length=50)
    credits: int | None = Field(default=None, gt=0, le=3)
    tags: list[str] | None = None

    _normalize_tags = field_validator("tags")(normalize_tags)


class CoursePublic(CourseBase):
    id: int


class TimetableCreate(SQLModel):
    course_info: CourseCreate
    start_time: datetime
    end_time: datetime

    @computed_field
    def duration(self) -> timedelta:
        return self.end_time - self.start_time
