import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import create_db_and_tables
from logging_setup import configure_logging, silence_uvicorn_access_log
from routers import auth, courses, students, users

configure_logging()
access_log = logging.getLogger("app.access")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    silence_uvicorn_access_log()   # here, because uvicorn sets up its loggers before starting the app
    create_db_and_tables()
    yield


app = FastAPI(title="Student Registration System", lifespan=lifespan)

# Middleware added later wraps the ones added earlier, so the timing middleware below runs outermost and also
# times (and labels) CORS preflight responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,   # exact origins only; config rejects "*"
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Process-Time", "Retry-After"],
)


@app.middleware("http")
async def log_and_time_requests(request: Request, call_next):
    """One log line per request: method, path, status and duration. Never the query string (email links carry
    tokens there), headers (Authorization) or bodies (passwords)."""
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        elapsed = time.perf_counter() - start
        access_log.error("%s %s 500 %.1fms", request.method, request.url.path, elapsed * 1000)
        raise
    elapsed = time.perf_counter() - start
    response.headers["X-Process-Time"] = f"{elapsed:.4f}"
    access_log.info("%s %s %d %.1fms", request.method, request.url.path, response.status_code, elapsed * 1000)
    return response


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(students.router)
app.include_router(courses.router)


@app.get("/")
async def home():
    return {"message": "LET'S GET YOU REGISTERED!"}
