"""Outgoing email. Routes call the send_* helpers (as background tasks); only send_email knows how mail
actually leaves the app, so adding SMTP later means adding a backend here and nothing else."""
import logging
from dataclasses import dataclass
from urllib.parse import urlencode

from config import settings

log = logging.getLogger("app.email")


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    body: str
    sender: str = ""


def send_email(message: EmailMessage) -> None:
    sender = message.sender or settings.email_from
    if settings.email_backend == "log":
        # Development stand-in for SMTP: the whole email, link included, goes to the server log.
        log.info("EMAIL from=%s to=%s subject=%r\n%s", sender, message.to, message.subject, message.body)
        return
    raise RuntimeError(f"Unknown EMAIL_BACKEND: {settings.email_backend}")


def verification_link(token: str) -> str:
    """Links to the frontend's verify page. The token sits after the "#", so browsers never send it to any
    server: it stays out of access logs, proxies and Referer headers. The page then calls GET /auth/verify."""
    return f"{settings.public_base_url}/app/#/verify?{urlencode({'token': token})}"


def send_verification_email(to: str, token: str) -> None:
    hours = settings.email_verification_expire_hours
    send_email(EmailMessage(
        to=to,
        subject="Verify your email address",
        body=(
            "Welcome! Please confirm your email address to finish signing up:\n\n"
            f"{verification_link(token)}\n\n"
            f"This link expires in {hours} hours. If you did not sign up, you can ignore this email."
        ),
    ))


def send_email_change_email(to: str, token: str) -> None:
    hours = settings.email_verification_expire_hours
    send_email(EmailMessage(
        to=to,
        subject="Confirm your new email address",
        body=(
            "Someone asked to change the login email of a student account to this address.\n"
            "If that was you, confirm it here:\n\n"
            f"{verification_link(token)}\n\n"
            f"This link expires in {hours} hours. Until then the old address stays the login email. "
            "If this wasn't you, ignore this email and nothing will change."
        ),
    ))
