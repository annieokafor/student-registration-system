import secrets
from typing import Annotated

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import select

from config import settings
from database import SessionDep
from dependencies import forbidden, unauthorized
from email_service import send_verification_email
from models import Message, ResendVerification, StudentCreate, StudentPublic, Token, User, utcnow
from ratelimit import hit as rate_limit_hit
from ratelimit import limit_per_ip
from routers.common import conflict, save
from routers.students import create_student_account
from security import (
    burn_password_check, create_access_token, create_email_token, decode_email_token, hash_password,
    needs_rehash, verify_password,
)

router = APIRouter(tags=["Authentication"])


@router.post(
    "/token",
    response_model=Token,
    summary="Log in with email and password to get an access token (rate-limited per IP)",
    dependencies=[Depends(limit_per_ip("login", "rate_limit_login"))],
)
def login_for_access_token(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep):
    """OAuth2 password flow: send `username` (your email) and `password` as form fields."""
    email = form.username.strip().lower()
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        burn_password_check(form.password)
        raise unauthorized("Incorrect email or password")
    if not verify_password(form.password, user.hashed_password):
        raise unauthorized("Incorrect email or password")
    # Checked only after the password, so these answers don't reveal which emails have accounts.
    if not user.is_active:
        raise forbidden("This account has been deactivated")
    if not user.is_verified:
        raise forbidden("Email not verified. Use the link we emailed you, or request a new one at "
                        "POST /auth/resend-verification.")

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
    summary="Sign yourself up as a student (public, rate-limited per IP)",
    dependencies=[Depends(limit_per_ip("register", "rate_limit_register"))],
)
def register(student_in: StudentCreate, session: SessionDep, background_tasks: BackgroundTasks):
    """Creates a student account and profile and emails a verification link; you can log in at POST /token once
    you have clicked it. The role is always `student`: sending a `role` (or any other unknown field) is
    rejected with 422. Track and level are chosen here; afterwards only an admin can change them."""
    student = create_student_account(session, student_in, verified=False)
    user = student.user
    background_tasks.add_task(send_verification_email, user.email, create_email_token(user.id, user.email))
    return StudentPublic.from_student(student)


def invalid_link(detail: str = "This verification link is not valid.") -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.get("/auth/verify", response_model=Message, summary="Confirm an email address from the emailed link")
def verify_email(token: Annotated[str, Query(min_length=1, max_length=2048)], session: SessionDep):
    """Handles both kinds of link: confirming the sign-up email, and confirming a requested new email.
    Clicking a sign-up link twice is fine. Any link stops working once the account's email has changed."""
    try:
        claims = decode_email_token(token)
    except jwt.ExpiredSignatureError:
        raise invalid_link("This verification link has expired. Request a new one.")
    except jwt.InvalidTokenError:
        raise invalid_link()

    user = session.get(User, claims.user_id)
    if user is None:
        raise invalid_link()

    if claims.change_id is None:
        if claims.email != user.email:
            raise invalid_link("This link is for an email address the account no longer uses.")
        if user.is_verified:
            return Message(message="Your email is already verified. You can log in.")
        user.email_verified_at = utcnow()
        save(session, user, "Could not verify the email")
        return Message(message="Email verified. You can now log in.")

    # A pending email change: the link must match the account's latest request, exactly.
    if (user.pending_email != claims.email or user.pending_email_change_id is None
            or not secrets.compare_digest(user.pending_email_change_id, claims.change_id)):
        raise invalid_link("This email-change link is no longer valid. A newer change may have replaced it.")
    taken = session.exec(select(User.id).where(User.email == claims.email, User.id != user.id)).first()
    if taken is not None:
        # Someone else took the address since the change was requested. Drop the request; it can never succeed.
        user.pending_email = None
        user.pending_email_change_id = None
        save(session, user, "Could not update the account")
        raise conflict(f"An account with email {claims.email} already exists. Request a different email.")
    user.email = claims.email
    user.pending_email = None
    user.pending_email_change_id = None
    user.email_verified_at = user.email_verified_at or utcnow()
    save(session, user, f"An account with email {claims.email} already exists")
    return Message(message=f"Your login email is now {claims.email}.")


@router.post(
    "/auth/resend-verification",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Email a new verification link (public, rate-limited per IP and per address)",
    dependencies=[Depends(limit_per_ip("resend", "rate_limit_resend_ip"))],
)
def resend_verification(body: ResendVerification, session: SessionDep, background_tasks: BackgroundTasks):
    """Always answers the same way, whether or not the email has an account, so it can't be used to find out
    who is registered. A link is only sent to an active account that is not verified yet."""
    rate_limit_hit("verification-email", body.email, settings.rate_limit_resend_email)
    user = session.exec(select(User).where(User.email == body.email)).first()
    if user is not None and user.is_active and not user.is_verified:
        background_tasks.add_task(send_verification_email, user.email, create_email_token(user.id, user.email))
    return Message(message="If that email has an account waiting for verification, a new link is on its way.")
