from enum import Enum

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ProgramTrack(str, Enum):
    APPLIED_MATH = "Applied Mathematics"
    COMPUTATIONAL_PHYSICS = "Computational Physics"
    BIOPHOTONICS = "Biophotonics"
    MATERIAL_SCIENCE = "Material Science"


class AcademicLevel(str, Enum):
    YEAR_100 = "100"
    YEAR_200 = "200"
    YEAR_300 = "300"


class StudentOrderBy(str, Enum):
    CREATED_AT = "created_at"
    NAME = "name"
    EMAIL = "email"


class CourseOrderBy(str, Enum):
    CREATED_AT = "created_at"
    NAME = "name"
    CODE = "code"


MAX_PAGE_SIZE = 100


class Pagination(BaseModel):
    skip: int = Field(default=0, ge=0, description="How many records to skip")
    limit: int = Field(default=20, ge=1, le=MAX_PAGE_SIZE, description=f"Page size, at most {MAX_PAGE_SIZE}")


class StudentQuery(Pagination):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, max_length=50, description="Part of the name, any case")
    email: EmailStr | None = Field(default=None, max_length=70)
    age: int | None = Field(default=None, gt=0)
    program: str | None = Field(default=None, max_length=100, description="Part of the program name, any case")
    track: ProgramTrack | None = None
    level: AcademicLevel | None = None
    order_by: StudentOrderBy = StudentOrderBy.CREATED_AT


class CourseQuery(Pagination):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, max_length=70, description="Part of the course name, any case")
    lecturer: str | None = Field(default=None, max_length=50, description="Part of the lecturer's name, any case")
    code: str | None = Field(default=None, examples=["MAT295"], pattern="^[A-Z]{3}[0-9]{3}$")
    credits: int | None = Field(default=None, ge=1, le=3)
    tag: list[str] | None = Field(default=None, description="Courses that have any of these tags (any case)")
    order_by: CourseOrderBy = CourseOrderBy.CREATED_AT

    @field_validator("tag")
    @classmethod
    def lowercase_tags(cls, tags: list[str] | None) -> list[str] | None:
        # Stored tags are lower-case (see models.normalize_tags), so match in lower case too.
        return [tag.strip().lower() for tag in tags] if tags is not None else None


class Cookies(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    theme: str = Field(default="light")
    font_size: int = Field(default=14)
    language: str = Field(default="en")


class LoginResponse(BaseModel):
    username: str
    status: str


class PreferencesResponse(BaseModel):
    userpreferences: Cookies


class CommonHeaders(BaseModel):
    x_token: str
    x_request_id: str | None = None
    accept_language: str = Field(default="en")
