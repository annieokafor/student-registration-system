# Roll Call: Student Registration System

Roll Call is a student registration web app. Students sign up, verify their email, browse the course catalogue and enrol in courses. Registrars and admins manage the courses.

It has a FastAPI backend with a SQLite database and a hand-built frontend served by the same app. There's no frontend framework and no build step.

> **Screenshots:** _add screenshots of the landing page, catalogue and staff desk here._

---

## Features

### For students
- Register, then verify the account through an emailed link.
- Log in and browse the course catalogue, with search and tag filters.
- Enrol in a course for semester 1 or 2, or drop it.
- See enrolled courses on a "My courses" page.
- Edit profile details and upload a profile picture (JPEG or PNG, up to 2 MB).

### For staff
- **Staff desk:** registrars and admins create, edit and delete courses and view each course's roster.
- **Roles:** admins can do everything. Registrars manage courses and enrolments. Students can only see and change their own data.

### Security
- OAuth2 password flow with JWT access tokens that expire after 30 minutes.
- Passwords hashed with argon2id.
- Clear 401 and 403 responses, and permissions checked on every request.
- New accounts can't log in until their email is verified.
- Email changes stay pending until the new address is confirmed, so a typo can't lock a student out.
- Rate limiting on login, registration and resending verification emails, with `Retry-After` on 429 responses.
- Uploads are checked by their actual file contents, limited in size and saved under random names.
- CORS restricted to configured origins.
- A strict Content-Security-Policy on the frontend.
- Request logging that never records passwords, tokens or query strings.

### Frontend
- Plain HTML, CSS and JavaScript with self-hosted fonts and no third-party scripts.
- An "Ink & Stamp" design: course cards shaped like ticket stubs that get an animated ENROLLED stamp.
- Four switchable backgrounds: Paper grain, Marigold mesh, Campus quilt and Night study (dark).
- Page transitions, loading skeletons and animated filtering.
- Respects the device's reduced-motion setting, with its own "calmer motion" switch as well.
- Responsive on phones and usable with a keyboard.

---

## Tech stack

| Area | Tools |
|---|---|
| Backend | FastAPI, Pydantic, pydantic-settings |
| Database | SQLModel on SQLite |
| Auth | PyJWT, argon2-cffi |
| Rate limiting | `limits` |
| Frontend | HTML, CSS, JavaScript (no framework), served with FastAPI `StaticFiles` |
| Testing | pytest with FastAPI's `TestClient` |

---

## Running it locally (Windows)

These steps use `python -m ...` to run every tool, so they also work on machines that block `.exe` launchers.

1. **Clone the repository**
   ```
   git clone https://github.com/annieokafor/student-registration-system.git
   cd student-registration-system
   ```

2. **Create and activate a virtual environment**
   ```
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
   If PowerShell blocks the activation script, run this once and then try again:
   ```
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

3. **Install the dependencies**
   ```
   python -m pip install -r requirements.txt
   ```

4. **Create your `.env` file**

   Copy `.env.example` to `.env`. Then generate a secret key:
   ```
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Paste the output after `APP_SECRET_KEY=` in `.env`, and set:
   ```
   PUBLIC_BASE_URL=http://127.0.0.1:8000
   ```
   `.env.example` lists every other setting, including CORS origins, rate limits and email options.

5. **Start the app**
   ```
   python -m uvicorn main:app --reload
   ```
   - The app is at **http://127.0.0.1:8000/app/**
   - The interactive API docs are at **http://127.0.0.1:8000/docs**

6. **Create the first admin.** Run this in a second terminal. It asks for the password with a hidden prompt.
   ```
   python -m create_admin --email admin@example.com
   ```

### About verification emails
Locally, no real email is sent. Each verification email, including its link, is printed in the server's terminal. Open that link in your browser to verify the account.

---

## Running the tests

```
python -m pytest
```

The tests use an in-memory database, so they never touch `app.db`. They cover:
- every role (anonymous, student, registrar, admin) against every protected endpoint
- 401 and 403 cases, and expired and tampered tokens
- registration, verification and email changes
- rate limits, uploads, CORS and the logging rules
- that the frontend pages are served

---

## Project structure

```
main.py             app setup, middleware, static frontend
config.py           settings loaded from .env
database.py         engine and session dependency
models.py           database tables
schemas.py          request and response models
security.py         password hashing and JWT
dependencies.py     shared dependencies (current user, roles)
ratelimit.py        rate limiting
email_service.py    email sending (logs to the console locally)
logging_setup.py    request logging
create_admin.py     command to create the first admin
routers/            API routes
frontend/           the Roll Call web app
tests/              pytest suite
```

---

## Known limitations

- Emails go to the server log. A real email service still needs to be connected.
- Logging out doesn't cancel a token. Tokens stay valid until they expire (30 minutes).
- Rate-limit counters are kept in memory, so they reset when the server restarts.
- The database uses SQLite and has no migrations yet. Changing the tables means deleting `app.db`.
- There are no endpoints yet for downloading uploaded assignment files.

---

## FastAPI topics covered

- Path and query parameters
- Request bodies, validation, `Field`s and nested models
- Forms and file uploads
- Cookies and headers
- Response models and status codes
- Error handling
- PUT and PATCH updates
- Dependencies, including `yield`
- Security with OAuth2 and JWT
- Middleware and CORS
- SQL databases
- Bigger applications with `APIRouter`
- Background tasks
- Static files
- Testing

Rate limiting from the advanced track is included too.

---

## Built with Claude

I built this project with Claude as part of my university's Claude Builder Club:

- **Claude (chat)** helped me plan the project, audit my original code, review each plan before I approved it, and work through setup problems on Windows.
- **Claude Code** wrote the code in separate passes: bug fixes, the database, authentication, email verification, and the frontend. Each pass started with a plan I reviewed, ended with tests, and was committed with Git.

I set the requirements, made the design decisions (for example the pending-email flow, the rate limits and the visual style), and tested the app myself in the browser.
