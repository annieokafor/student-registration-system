from datetime import datetime,timedelta
from pydantic import BaseModel,EmailStr,Field,ConfigDict,computed_field
from typing import Union
from fastapi import Query
from enum import Enum

class ProgramTrack(str, Enum):
    APPLIED_MATH = "Applied Mathematics"
    COMPUTATIONAL_PHYSICS = "Computational Physics"
    BIOPHOTONICS = "Biophotonics"
    MATERIAL_SCIENCE = "Material Science"

class AcademicLevel(str, Enum):
    YEAR_100 = "100"
    YEAR_200 = "200"
    YEAR_300 = "300"

class OrderByDirection(str, Enum):
    CREATED_AT = "created_at"
    NAME = "name"
    EMAIL = "email"

class StudentBase(BaseModel):
    model_config=ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=50)
    age: int = Field(gt=0, lt=120)
    program: str = Field(description="The program offered by the student", max_length=100)

class StudentInput(StudentBase):
    model_config=ConfigDict(
        json_schema_extra={
            "examples":[{
                "name":"Anthonia Okafor",
                "age":20,
                "program":"Physics",
                "email":"annie54@gmail.com",
                "track":"Computational Physics",
                "level":"300"
            }]
        }
    )
    email: EmailStr = Field(max_length=70)
    registration_date_time: datetime = Field(default_factory=datetime.now)
    password:str
    track: ProgramTrack  # This restricts the JSON body to exactly four allowed tracks in the dropdown
    level: AcademicLevel = AcademicLevel.YEAR_300
    
class StudentOutput(StudentBase):
    # Output models filter what is returned, so extra fields (email, hashed_password) are dropped, not rejected
    model_config=ConfigDict(extra="ignore")
    registration_date_time: datetime = Field(default_factory=datetime.now)
    track: ProgramTrack
    level: AcademicLevel

class StudentInDB(StudentBase):
    email: EmailStr = Field(max_length=70)
    hashed_password: str
    registration_date_time: datetime
    track: ProgramTrack
    level: AcademicLevel

class Studentquery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str|None=Field(default=None,max_length=50,min_length=3)
    email: EmailStr|None=Field(default=None,max_length=50)
    age: int|None=Field(default=None,gt=0)
    program: str|None=Field(default=None,description="Program read by the Student",max_length=100)
    limit:int=Field(default=1,description="Limit to the pages",gt=0)
    skip:int=Field(gt=0,default=1)
    order_by: OrderByDirection = OrderByDirection.CREATED_AT

class Course(BaseModel):
    model_config=ConfigDict(extra="forbid")
    CourseName:str=Field(description="Name of the course",examples=["Introduction to python programming"],max_length=70)
    CourseCode:str=Field(max_length=15,examples=["PHY262"],pattern="^[A-Z]{3}[0-9]{3}$")
    Lecturer:str=Field(max_length=50,description="Lecturer to teach the course provided",examples=["Dr.Akyana"])
    Credits:int=Field(gt=0,examples=[2],le=3)
    Tags:list[str]=Field(description="These are usually labels",examples=["Python"])

class TimetableCreate(BaseModel):
    course_info: Course
    start_time: datetime
    end_time: datetime

    @computed_field
    def duration(self) -> timedelta:
        return self.end_time - self.start_time

class Enrollment(BaseModel):
    student:StudentInput
    course:Course
    semester:Union[str,int]=Field(default=2,examples=["One"])
    status:bool=Field(default=True)
    enrollmentDate:datetime

class Coursequery(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    lecturer: str|None = Field(default=None, title="Name of the lecturer", max_length=40)
    courseCode: str|None = Field(default=None, examples=["MAT295"], pattern="^[A-Z]{3}[0-9]{3}$")
    creditRange: int|None = Field(default=None, description="Credit hours for the course", ge=1, lt=4)
    tag: list[str]| None= Field(default=None)
    order_by:str=Field(default="created_at")

class Cookies(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    theme:str=Field(default="light")
    font_size:int=Field(default=14)
    language:str=Field(default="en")

class LoginResponse(BaseModel):
    username:str
    status:str

class PreferencesResponse(BaseModel):
    userpreferences:Cookies

class CommonHeaders(BaseModel):
    x_token:str
    x_request_id:str|None=None
    accept_language:str=Field(default="en")