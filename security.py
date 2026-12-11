from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from config import settings

# argon2id with argon2-cffi's recommended defaults. Tests swap in a cheaper hasher.
password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return password_hasher.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(hashed: str) -> bool:
    return password_hasher.check_needs_rehash(hashed)


@cache
def _dummy_hash() -> str:
    return hash_password("dummy-password-for-timing")


def burn_password_check(password: str) -> None:
    """Spend the same time as a real check, so a login for an unknown email is not measurably faster."""
    verify_password(password, _dummy_hash())


# Both kinds of token are signed with the same key, so each carries its own audience and each decoder accepts
# only its own: a verification link can never be used to log in, and a login token can never verify an email.
ACCESS_AUDIENCE = "access"
EMAIL_AUDIENCE = "email-verification"


def _encode(claims: dict, audience: str, expires_delta: timedelta) -> str:
    now = datetime.now(timezone.utc)
    payload = {**claims, "aud": audience, "iat": now, "exp": now + expires_delta}
    return jwt.encode(payload, settings.app_secret_key, algorithm=settings.jwt_algorithm)


def _decode(token: str, audience: str, required: list[str]) -> dict:
    return jwt.decode(
        token,
        settings.app_secret_key,
        algorithms=[settings.jwt_algorithm],
        audience=audience,
        options={"require": ["sub", "exp", "iat", "aud", *required]},
    )


def _user_id(payload: dict) -> int:
    try:
        return int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise jwt.InvalidTokenError("sub is not a user id") from exc


def create_access_token(user_id: int, expires_delta: timedelta | None = None) -> str:
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    return _encode({"sub": str(user_id)}, ACCESS_AUDIENCE, expires_delta)


def decode_access_token(token: str) -> int:
    """Return the user id in the token. Raises jwt.InvalidTokenError (incl. ExpiredSignatureError) if not valid."""
    return _user_id(_decode(token, ACCESS_AUDIENCE, []))


@dataclass(frozen=True)
class EmailClaims:
    user_id: int
    email: str
    change_id: str | None   # None: confirms the sign-up email. Set: confirms one specific pending email change.


def create_email_token(user_id: int, email: str, change_id: str | None = None,
                       expires_delta: timedelta | None = None) -> str:
    if expires_delta is None:
        expires_delta = timedelta(hours=settings.email_verification_expire_hours)
    claims = {"sub": str(user_id), "email": email}
    if change_id is not None:
        claims["change_id"] = change_id
    return _encode(claims, EMAIL_AUDIENCE, expires_delta)


def decode_email_token(token: str) -> EmailClaims:
    """Raises jwt.ExpiredSignatureError for an expired link and jwt.InvalidTokenError for anything else wrong."""
    payload = _decode(token, EMAIL_AUDIENCE, ["email"])
    change_id = payload.get("change_id")
    if not isinstance(payload["email"], str) or not (change_id is None or isinstance(change_id, str)):
        raise jwt.InvalidTokenError("malformed email token")
    return EmailClaims(user_id=_user_id(payload), email=payload["email"], change_id=change_id)
