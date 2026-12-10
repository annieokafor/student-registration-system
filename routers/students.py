from fastapi import APIRouter,Path,Query,Cookie,Header,status,Form,HTTPException,File,UploadFile
from typing import Annotated
from fastapi.encoders import jsonable_encoder
from schemas import StudentInput,Studentquery,Cookies,StudentOutput,StudentInDB,AcademicLevel, ProgramTrack

router=APIRouter(
    prefix="/student",
    tags=["Students"]
)
@router.get("/filter")
async def filter_students(
    track: Annotated[ProgramTrack | None, Query(description="Filter by track")] = None,
    level: Annotated[AcademicLevel | None, Query(description="Filter by academic level")] = None
):
    results = []
    # track.value gives the exact string value (e.g., "Computational Physics")
    #But track alone will return ProgramTrack.Computational Physics
    if track:
        results.append(f"Filtering by track: {track.value}")
    if level:
        results.append(f"Filtering by level: {level.value}")
        
    return {
        "filters_applied": results,
        "selected_track": track.value if track else None,
        "selected_level": level.value if level else None
    }

@router.post(
        "/login/",
        status_code=status.HTTP_200_OK,
        response_model=StudentOutput,
        response_model_exclude_none=True,
        #Documentation :)
        description="This part allows you login or access your identity",
        summary="Allows client to login",
        #Schema and Life-cycle settings
        include_in_schema=True,
        deprecated=False #yhh..We need this part mostdef.

        )
async def login(
    username:Annotated[str,Form()],
    password:Annotated[str,Form()]
):
    return{
        "username":username,
        "status":"authenticated"
    }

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

@router.get(
        "/preferences/",
        status_code=status.HTTP_200_OK,
        response_model=StudentOutput,
        response_model_exclude_none=True,
        #Documentation :)
        description="This is all about client preferences",
        summary="Allows the client to get preferences",
        #Schema and Life-cycle settings
        include_in_schema=True,
        deprecated=False
        ) #yhh..We need this part mostdef.)
async def userpreferences(prefs:Annotated[Cookies,Cookie()]):
    return{
        "userpreferences":prefs.model_dump()
    }

@router.get("/verify-header/")
async def verify_header(x_app_secret_key: Annotated[str | None, Header()] = None):
    secret_key = "superdupersecretkey.3c"
    if x_app_secret_key != secret_key:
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

@router.get("/verifyheader/")
async def verify_header(x_app_secret_key:Annotated[str|None,Header()]=None):
    secret_key="superdupersecretkey.3c"
    if x_app_secret_key == secret_key:
            raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Unauthorised access!"
        )

async def fake_password_hasher(raw_password:str):
    return "studying_is_fun" + raw_password

async def fake_save_student(student_in:StudentInput):
    hashed_password=await fake_password_hasher(student_in.password)
    student_in_db=StudentInDB(**student_in.model_dump(),hashed_password=hashed_password)
    return student_in_db

@router.post("/",
    response_model=StudentOutput,
    status_code=status.HTTP_201_CREATED,
    summary="Created a new student")
async def save_and_create_students(student:StudentInput):
    student_saved=await fake_save_student(student)
    return student_saved

fake_db={}
@router.post("/", response_model=StudentOutput, status_code=status.HTTP_201_CREATED)
async def create_student(student_in_DBstorage: StudentInput):
    json_compatible_student_data=jsonable_encoder(student_in_DBstorage)
    

@router.post("/", response_model=StudentOutput, status_code=status.HTTP_201_CREATED)
async def create_student(student: StudentInput):
    #This is for the Enum part..makes it cleaner.
    print(f"Creating student in track: {student.track.value}")
    return student

@router.get("/search/")
async def search_student(filterqueries:Annotated[Studentquery,Query()]):
    return{"filterby":filterqueries.model_dump()}

@router.get("/{studentID}/")
async def get_students(studentID:int=Path(gt=0,description="Get students by ID",examples=[7])):
    if studentID>5000:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You exceeded threshold of 5000!"
        )
    return{
        "studentID":studentID
    }