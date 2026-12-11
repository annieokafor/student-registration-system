import os

# Must be set before config.py is imported: no real secret needed, and no app.db file written.
os.environ.setdefault("APP_SECRET_KEY", "test-secret")
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

import models  # noqa: F401
from database import get_session
from main import app


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


STUDENT = {
    "name": "Anthonia Okafor",
    "age": 20,
    "program": "Physics",
    "email": "annie54@gmail.com",
    "password": "a-strong-password",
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


@pytest.fixture
def make_student(client):
    def make(**overrides):
        response = client.post("/student/", json={**STUDENT, **overrides})
        assert response.status_code == 201, response.text
        return response.json()
    return make


@pytest.fixture
def make_course(client):
    def make(**overrides):
        response = client.post("/courses/", json={**COURSE, **overrides})
        assert response.status_code == 201, response.text
        return response.json()
    return make
