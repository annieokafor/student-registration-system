from contextlib import asynccontextmanager

from fastapi import FastAPI

from database import create_db_and_tables
from routers import auth, courses, students, users


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_db_and_tables()
    yield


app = FastAPI(title="Student Registration System", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(students.router)
app.include_router(courses.router)


@app.get("/")
async def home():
    return {"message": "LET'S GET YOU REGISTERED!"}
