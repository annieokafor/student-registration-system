from datetime import datetime, timedelta, timezone

from pydantic import ConfigDict, EmailStr, computed_field, field_validator, model_validator
from sqlalchemy import JSON, CheckConstraint, Column, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

from schemas import AcademicLevel, ProgramTrack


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


# ---------------------------------------------------------------- students

class StudentBase(SQLModel):
    name: str = Field(min_length=3, max_length=50)
    age: int = Field(gt=0, lt=120)
    program: str = Field(max_length=100, description="The program offered by the student")
    email: EmailStr = Field(max_length=70)
    track: ProgramTrack
    level: AcademicLevel = AcademicLevel.YEAR_300


class Student(StudentBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(max_length=70, unique=True, index=True)
    hashed_password: str
    registration_date_time: datetime = Field(default_factory=utcnow)

    enrollments: list[Enrollment] = Relationship(
        back_populates="student", cascade_delete=True, passive_deletes=True
    )


class StudentCreate(StudentBase):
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
    password: str = Field(min_length=1)

    _lower_email = field_validator("email")(_normalize_email)


class StudentUpdate(StudentBase):
    """PUT: every editable field is required. The password is not changed here."""
    model_config = ConfigDict(extra="forbid")

    level: AcademicLevel

    _lower_email = field_validator("email")(_normalize_email)


class StudentPatch(PatchModel):
    """PATCH: send only the fields you want to change."""

    name: str | None = Field(default=None, min_length=3, max_length=50)
    age: int | None = Field(default=None, gt=0, lt=120)
    program: str | None = Field(default=None, max_length=100)
    email: EmailStr | None = Field(default=None, max_length=70)
    track: ProgramTrack | None = None
    level: AcademicLevel | None = None

    _lower_email = field_validator("email")(_normalize_email)


class StudentPublic(StudentBase):
    id: int
    registration_date_time: datetime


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
