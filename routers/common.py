from typing import TypeVar

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, select

T = TypeVar("T", bound=SQLModel)


def get_or_404(session: Session, model: type[T], record_id: int) -> T:
    record = session.get(model, record_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{model.__name__} {record_id} not found",
        )
    return record


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def save(session: Session, record: T, conflict_detail: str) -> T:
    """Commit and refresh; a unique-constraint race the pre-checks missed becomes a 409, not a 500."""
    session.add(record)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise conflict(conflict_detail)
    session.refresh(record)
    return record


def ensure_email_free(session: Session, email: str, exclude_user_id: int | None = None) -> None:
    from models import User  # local import: models is not needed by the other helpers

    statement = select(User.id).where(User.email == email)
    if exclude_user_id is not None:
        statement = statement.where(User.id != exclude_user_id)
    if session.exec(statement).first() is not None:
        raise conflict(f"An account with email {email} already exists")
