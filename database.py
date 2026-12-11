import sqlite3
from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import event, inspect
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

from config import settings

# check_same_thread=False: FastAPI may use a session from a different thread than the one that opened it.
engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})


@event.listens_for(Engine, "connect")
def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    # SQLite ignores foreign keys (and ON DELETE CASCADE) unless this is set on every connection.
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


class OutdatedDatabaseError(RuntimeError):
    pass


def check_schema_is_current(bind=None) -> None:
    """create_all() adds missing tables but never changes existing ones, so a database made by an
    older version of the app would fail later, mid-request. Stop at startup with a clear message instead."""
    inspector = inspect(bind or engine)
    outdated = False
    if inspector.has_table("student"):
        columns = {column["name"] for column in inspector.get_columns("student")}
        outdated = "user_id" not in columns or "hashed_password" in columns
    if inspector.has_table("user"):
        columns = {column["name"] for column in inspector.get_columns("user")}
        outdated = outdated or not {"email_verified_at", "pending_email", "pending_email_change_id"} <= columns
    if outdated:
        raise OutdatedDatabaseError(
            f"The database at {settings.database_url} was created by an older version of this app. "
            "It has no migration path: delete the file and restart the app, "
            "then run `python -m create_admin` to create the first admin."
        )


def create_db_and_tables(bind=None) -> None:
    import models  # noqa: F401  (registers the tables on SQLModel.metadata)

    check_schema_is_current(bind)
    SQLModel.metadata.create_all(bind or engine)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
