from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from database import SessionDep
from models import User
from schemas import Role
from security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def unauthorized(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def forbidden(detail: str = "You do not have permission to do this") -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def get_current_user(token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep) -> User:
    """401 for any token problem; the user is re-read from the database so role and status are always current."""
    try:
        user_id = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise unauthorized("Token has expired")
    except jwt.InvalidTokenError:
        raise unauthorized()
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[User], User]:
    """403 when the (valid) user does not have one of these roles."""
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise forbidden()
        return user
    return check


AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
StaffUser = Annotated[User, Depends(require_roles(Role.ADMIN, Role.REGISTRAR))]


def own_student_id(user: User) -> int | None:
    return user.student.id if user.role == Role.STUDENT and user.student else None


def ensure_can_access_student(user: User, student_id: int, *staff_roles: Role) -> None:
    """Staff in staff_roles may act on any student; a student only on their own record. Checked before the
    lookup, so a student asking about someone else gets 403 whether or not that record exists."""
    if user.role in staff_roles:
        return
    if own_student_id(user) == student_id:
        return
    raise forbidden()
