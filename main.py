from fastapi import FastAPI
from routers import students,courses

app=FastAPI(title="Student Registration System")

app.include_router(students.router)
app.include_router(courses.router)

@app.get("/")
async def home():
    return{"message":"LET'S GET YOU REGISTERED!"}