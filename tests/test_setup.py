"""The first-admin command and the outdated-database check."""
import pytest
from sqlalchemy import text
from sqlmodel import Session, create_engine, select
from sqlmodel.pool import StaticPool

import create_admin
from database import OutdatedDatabaseError, create_db_and_tables
from models import User
from schemas import Role
from security import verify_password


def test_create_admin_from_env_password(engine, client, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-password-123")
    assert create_admin.main(["--email", " Boss@Uni.edu "], engine=engine) == 0
    assert "Created admin boss@uni.edu" in capsys.readouterr().out

    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == "boss@uni.edu")).one()
    assert user.role == Role.ADMIN and user.is_active
    assert user.email_verified_at is not None             # the first admin is verified automatically
    assert verify_password("admin-password-123", user.hashed_password)

    token = client.post("/token", data={"username": "boss@uni.edu", "password": "admin-password-123"})
    assert token.status_code == 200
    headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
    assert client.get("/users/", headers=headers).status_code == 200


def test_create_admin_refuses_an_existing_email(engine, monkeypatch, capsys):
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-password-123")
    assert create_admin.main(["--email", "boss@uni.edu"], engine=engine) == 0
    monkeypatch.setenv("ADMIN_PASSWORD", "a-different-password")
    assert create_admin.main(["--email", "boss@uni.edu"], engine=engine) == 1
    assert "already exists" in capsys.readouterr().err
    with Session(engine) as session:
        user = session.exec(select(User)).one()
    assert verify_password("admin-password-123", user.hashed_password)   # unchanged


@pytest.mark.parametrize("email, password", [("not-an-email", "admin-password-123"), ("boss@uni.edu", "short")])
def test_create_admin_validates_input(engine, monkeypatch, email, password):
    monkeypatch.setenv("ADMIN_PASSWORD", password)
    assert create_admin.main(["--email", email], engine=engine) == 2
    with Session(engine) as session:
        assert session.exec(select(User)).first() is None


def test_create_admin_without_terminal_or_env_password_stops(engine, monkeypatch):
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    with pytest.raises(SystemExit):
        create_admin.main(["--email", "boss@uni.edu"], engine=engine)


def test_database_from_before_accounts_is_refused_with_a_clear_message():
    old = create_engine("sqlite://", poolclass=StaticPool)
    with old.begin() as connection:
        connection.execute(text(
            "CREATE TABLE student (id INTEGER PRIMARY KEY, name TEXT, email TEXT, hashed_password TEXT)"
        ))
    with pytest.raises(OutdatedDatabaseError, match="delete the file"):
        create_db_and_tables(old)


def test_current_database_passes_the_check(engine):
    create_db_and_tables(engine)   # already up to date: no error


def test_database_from_before_email_verification_is_refused():
    old = create_engine("sqlite://", poolclass=StaticPool)
    with old.begin() as connection:
        connection.execute(text(
            'CREATE TABLE "user" (id INTEGER PRIMARY KEY, email TEXT, hashed_password TEXT, role TEXT, '
            "is_active BOOLEAN, created_at DATETIME)"
        ))
    with pytest.raises(OutdatedDatabaseError):
        create_db_and_tables(old)
