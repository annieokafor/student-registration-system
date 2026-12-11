import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from config import BASE_DIR, settings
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


def content_security_policy(style_src: str = "'self'") -> str:
    return "; ".join([
        "default-src 'self'",
        "script-src 'self'",          # no inline scripts, no eval, no other origins
        f"style-src {style_src}",
        "img-src 'self' blob: data:",  # blob: for the profile photo, fetched with the Bearer token
        "font-src 'self'",
        "connect-src 'self'",         # the token can only ever be sent back to this origin
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


# Sent with every frontend file. The CSP is the main defence for the token kept in sessionStorage: an
# injected <script> or onclick=... simply doesn't run. The app itself has no inline styles either; only the
# Phase 1 style preview page uses style="..." attributes, so only it is allowed them.
FRONTEND_SECURITY_HEADERS = {
    "Content-Security-Policy": content_security_policy(),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
PREVIEW_PAGE = "/app/preview.html"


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
    if request.url.path == "/app" or request.url.path.startswith("/app/"):
        response.headers.update(FRONTEND_SECURITY_HEADERS)
        if request.url.path == PREVIEW_PAGE:
            response.headers["Content-Security-Policy"] = content_security_policy("'self' 'unsafe-inline'")
    response.headers["X-Process-Time"] = f"{elapsed:.4f}"
    access_log.info("%s %s %d %.1fms", request.method, request.url.path, response.status_code, elapsed * 1000)
    return response


app.include_router(auth.router)
app.include_router(users.router)
app.include_router(students.router)
app.include_router(courses.router)


# The student frontend: plain HTML/CSS/JS served as static files at /app/ (API routes stay where they are).
app.mount("/app", StaticFiles(directory=BASE_DIR / "frontend", html=True), name="frontend")


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse("/app/")
