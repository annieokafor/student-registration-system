from typing import TypeVar

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel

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
