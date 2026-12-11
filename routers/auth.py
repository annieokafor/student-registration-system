from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.security import OAuth2PasswordRequestForm

from config import settings
from database import SessionDep
from dependencies import forbidden, unauthorized
from models import StudentCreate, StudentPublic, Token, User
from routers.students import create_student_account
from security import burn_password_check, create_access_token, hash_password, needs_rehash, verify_password
from sqlmodel import select

router = APIRouter(tags=["Authentication"])


@router.post("/token", response_model=Token, summary="Log in with email and password to get an access token")
def login_for_access_token(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep):
    """OAuth2 password flow: send `username` (your email) and `password` as form fields."""
    email = form.username.strip().lower()
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        burn_password_check(form.password)
        raise unauthorized("Incorrect email or password")
    if not verify_password(form.password, user.hashed_password):
        raise unauthorized("Incorrect email or password")
    if not user.is_active:
        raise forbidden("This account has been deactivated")

    if needs_rehash(user.hashed_password):
        # Hashing parameters were strengthened since this password was saved: upgrade it now.
        user.hashed_password = hash_password(form.password)
        session.add(user)
        session.commit()

    return Token(
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post(
    "/auth/register",
    response_model=StudentPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Sign yourself up as a student (public)",
)
def register(student_in: StudentCreate, session: SessionDep):
    """Creates a student account and profile. The role is always `student`: sending a `role` (or any other
    unknown field) is rejected with 422. Track and level are chosen here; afterwards only an admin can change
    them. Log in at POST /token."""
    return create_student_account(session, student_in)
