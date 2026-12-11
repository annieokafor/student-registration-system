from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response, status
from sqlmodel import select

from database import SessionDep
from dependencies import AdminUser, CurrentUser, forbidden
from models import PasswordChange, StaffCreate, User, UserAdminPatch, UserPublic, utcnow
from routers.common import conflict, ensure_email_free, get_or_404, save
from schemas import Pagination, Role
from security import hash_password, verify_password

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserPublic, summary="The logged-in account")
def read_me(user: CurrentUser):
    return UserPublic.from_user(user)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT, summary="Change your own password")
def change_my_password(body: PasswordChange, user: CurrentUser, session: SessionDep):
    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    user.hashed_password = hash_password(body.new_password)
    session.add(user)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/", response_model=UserPublic, status_code=status.HTTP_201_CREATED,
             summary="Create an admin or registrar account (admin only)")
def create_staff_user(body: StaffCreate, _admin: AdminUser, session: SessionDep):
    ensure_email_free(session, body.email)
    # Staff accounts are verified straight away: the admin vouches for the address.
    user = User(email=body.email, hashed_password=hash_password(body.password), role=body.role,
                email_verified_at=utcnow())
    return UserPublic.from_user(save(session, user, f"An account with email {body.email} already exists"))


@router.get("/", response_model=list[UserPublic], summary="List accounts (admin only)")
def list_users(
    page: Annotated[Pagination, Query()],
    _admin: AdminUser,
    session: SessionDep,
    role: Role | None = None,
):
    statement = select(User)
    if role is not None:
        statement = statement.where(User.role == role)
    users = session.exec(statement.order_by(User.id).offset(page.skip).limit(page.limit)).all()
    return [UserPublic.from_user(user) for user in users]


@router.patch("/{user_id}", response_model=UserPublic, summary="Change an account's role or active status (admin only)")
def update_user(user_id: Annotated[int, Path(gt=0)], body: UserAdminPatch, admin: AdminUser, session: SessionDep):
    target = get_or_404(session, User, user_id)
    changes = body.model_dump(exclude_unset=True)
    if target.id == admin.id and changes:
        # Prevents an admin from locking everyone out by demoting or deactivating themselves.
        raise forbidden("You cannot change your own role or active status")
    new_role = changes.get("role")
    if new_role is not None and new_role != target.role and Role.STUDENT in (new_role, target.role):
        raise conflict("Student accounts are tied to a student profile: their role cannot be changed, "
                       "and staff accounts cannot become students")
    target.sqlmodel_update(changes)
    return UserPublic.from_user(save(session, target, "Could not update account"))
