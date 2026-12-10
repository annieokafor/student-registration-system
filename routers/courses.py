from datetime import datetime, timedelta
from typing import Annotated, Union
from fastapi import APIRouter, Query, Body,status,Form,UploadFile,File
from schemas import Course, Enrollment,Coursequery

router = APIRouter(
    prefix="/courses",
    tags=["Courses"]
)

@router.post(
        "/",
        status_code=status.HTTP_201_CREATED,
        summary="Create a new course"
        )
async def create_course(course: Course):
    return {"Course": course}

@router.get(
        "/search/",
        status_code=status.HTTP_200_OK,
        summary="Search and filter courses"
        )
async def search_courses(
    filter_query:Annotated[Coursequery,Query()]
):
    return {
        "filters":filter_query.model_dump(exclude_none=True)
    }

@router.post(
        "/timetable/",
        status_code=status.HTTP_201_CREATED,
        summary="Create new course timetable"
        )
async def course_timetable(
    courseInfo: Course,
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

@router.post("/{courseID}/enroll/")
async def enroll_courses(courseID: int, enrollment: Enrollment):
    return {"EnrollmentInfo": enrollment}

@router.post("/{course_id}/submit-assignment")
async def submit_assignment(
    course_id: int,
    student_id: Annotated[int, Form()],
    notes: Annotated[str, Form()],
    document: Annotated[UploadFile, File()]
):
    # Read and save the assignment PDF
    contents = await document.read()
    filename = f"course_{course_id}_student_{student_id}.pdf"
    
    with open(filename, "wb") as f:
        f.write(contents)

    return {
        "course_id": course_id,
        "student_id": student_id,
        "notes": notes,
        "file_saved": filename
    }