import os

# Set before config.py is imported: a fixed test secret, and no app.db file written.
os.environ["APP_SECRET_KEY"] = "test-secret-key-that-is-at-least-32-characters"
os.environ["DATABASE_URL"] = "sqlite://"

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

import email_service
import models  # noqa: F401
import ratelimit
import security
from config import settings
from database import get_session
from main import app
from models import Student, User, utcnow
from schemas import Role

# Real argon2id, but with the cheapest parameters, so the suite does not spend ~0.1 s per hash.
security.password_hasher = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)

PASSWORD = "correct-horse-battery"

STUDENT = {
    "name": "Anthonia Okafor",
    "age": 20,
    "program": "Physics",
    "email": "annie54@gmail.com",
    "password": PASSWORD,
    "track": "Computational Physics",
    "level": "300",
}

COURSE = {
    "name": "Introduction to python programming",
    "code": "PHY262",
    "lecturer": "Dr.Akyana",
    "credits": 2,
    "tags": ["Python"],
}


def bearer(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {security.create_access_token(user_id)}"}


def create_user(session: Session, email: str, role: Role, password: str = PASSWORD, is_active: bool = True,
                verified: bool = True) -> User:
    user = User(email=email, hashed_password=security.hash_password(password), role=role, is_active=is_active,
                email_verified_at=utcnow() if verified else None)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def create_student(session: Session, email: str, password: str = PASSWORD, verified: bool = True,
                   **profile) -> Student:
    """A student account and profile written straight to the database (no API call)."""
    fields = {"name": "Test Student", "age": 20, "program": "Physics", "track": "Biophotonics", "level": "200"}
    fields.update(profile)
    user = User(email=email, hashed_password=security.hash_password(password), role=Role.STUDENT,
                email_verified_at=utcnow() if verified else None)
    student = Student(**fields, user=user)
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


@dataclass
class Outbox:
    """Every email the app "sent" during a test (they still go to the log as well)."""
    messages: list[email_service.EmailMessage] = field(default_factory=list)

    def to(self, address: str) -> list[email_service.EmailMessage]:
        return [m for m in self.messages if m.to == address]

    def last_token(self, address: str) -> str:
        """The token from the link in the latest email sent to `address`."""
        link = re.search(r"https?://\S+/app/#/verify\?\S+", self.to(address)[-1].body).group(0)
        return parse_qs(urlsplit(link).fragment.partition("?")[2])["token"][0]


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    box = Outbox()
    real_send = email_service.send_email

    def record_and_send(message):
        box.messages.append(message)
        real_send(message)

    monkeypatch.setattr(email_service, "send_email", record_and_send)
    return box


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    ratelimit.reset()
    yield
    ratelimit.reset()


@pytest.fixture(autouse=True)
def upload_dir(tmp_path, monkeypatch):
    directory = tmp_path / "uploads"
    monkeypatch.setattr(settings, "upload_dir", directory)
    return directory


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def admin(session):
    return create_user(session, "admin@uni.edu", Role.ADMIN)


@pytest.fixture
def admin_headers(admin):
    return bearer(admin.id)


@pytest.fixture
def registrar(session):
    return create_user(session, "registrar@uni.edu", Role.REGISTRAR)


@pytest.fixture
def registrar_headers(registrar):
    return bearer(registrar.id)


@pytest.fixture
def login(client):
    def login(email: str, password: str = PASSWORD) -> dict[str, str]:
        response = client.post("/token", data={"username": email, "password": password})
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}
    return login


@pytest.fixture
def make_student(client, admin_headers):
    """Create a student through the API as admin; returns the response body."""
    def make(**overrides):
        response = client.post("/student/", json={**STUDENT, **overrides}, headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()
    return make


@pytest.fixture
def make_course(client, admin_headers):
    def make(**overrides):
        response = client.post("/courses/", json={**COURSE, **overrides}, headers=admin_headers)
        assert response.status_code == 201, response.text
        return response.json()
    return make


@pytest.fixture
def student(make_student):
    return make_student()


@pytest.fixture
def student_headers(student, login):
    return login(student["email"])
