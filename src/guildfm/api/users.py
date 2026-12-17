"""User management for admins: list, add, rename, change roles, reset passwords, delete."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from guildfm.accounts import create_user, find_user, reset_password, temporary_password
from guildfm.api.account import forget_avatar
from guildfm.api.schemas import NameIn, NewUserIn, RoleIn, TemporaryPasswordOut, UserOut
from guildfm.auth import require
from guildfm.db import get_session
from guildfm.mags.marks import big, lookup
from guildfm.models import User
from guildfm.permissions import Permission

router = APIRouter(prefix="/users")
Db = Annotated[AsyncSession, Depends(get_session)]
Admin = Annotated[User, require(Permission.MANAGE_USERS)]


async def someone_else(user_id: int, admin: User, db: AsyncSession) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="There's no such user.")
    if user.id == admin.id:
        raise HTTPException(status_code=403, detail="Another admin has to change your account.")
    return user


@router.get("", openapi_extra=lookup("list_users", "users"))
async def list_users(_: Admin, db: Db) -> list[UserOut]:
    """Everyone with an account, by name: their username, display name and role."""
    users = await db.scalars(select(User).order_by(func.lower(User.display_name)))
    return [UserOut.model_validate(user) for user in users]


@router.post(
    "",
    status_code=201,
    openapi_extra=big(
        "add_user", "users", "Add {display_name} ({username})", secret=("temporary_password",)
    ),
)
async def add_user(body: NewUserIn, _: Admin, db: Db) -> TemporaryPasswordOut:
    """Add someone, as a user. They get a temporary password to sign in with, which they change
    the first time."""
    if await find_user(db, body.username):
        raise HTTPException(status_code=409, detail="That username is taken.")
    password = temporary_password()
    try:
        user = await create_user(
            db,
            username=body.username,
            display_name=body.display_name,
            password=password,
            must_change_password=True,
        )
        await db.commit()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="That username is taken.") from None
    return TemporaryPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


@router.patch("/{user_id}", openapi_extra=big("change_role", "users", "Make {user_id} {role}"))
async def change_role(user_id: int, body: RoleIn, admin: Admin, db: Db) -> UserOut:
    """Change someone's role: user, curator or admin. Nobody can change their own."""
    user = await someone_else(user_id, admin, db)
    user.role = body.role
    await db.commit()
    return UserOut.model_validate(user)


@router.put("/{user_id}/name", openapi_extra=big("rename_user", "users", "Rename {user_id}"))
async def rename(user_id: int, body: NameIn, admin: Admin, db: Db, request: Request) -> UserOut:
    """A new display name, username or both. Unlike names people pick for themselves, these
    aren't checked by the AI, as when an admin adds someone. They stay signed in, and sign in
    with the new username from then on."""
    user = await someone_else(user_id, admin, db)
    taken = await find_user(db, body.username)
    if taken and taken.id != user.id:
        raise HTTPException(status_code=409, detail="That username is taken.")
    user.username, user.display_name = body.username, body.display_name
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="That username is taken.") from None
    # Their name shows on requests in the queue and on Now Playing.
    await request.app.state.queue.changed()
    return UserOut.model_validate(user)


@router.post(
    "/{user_id}/reset-password",
    openapi_extra=big(
        "reset_password", "users", "Reset {user_id}'s password", secret=("temporary_password",)
    ),
)
async def reset(user_id: int, admin: Admin, db: Db, request: Request) -> TemporaryPasswordOut:
    """A temporary password for someone who has forgotten theirs. They're signed out everywhere
    and choose a new one when they next sign in."""
    user = await someone_else(user_id, admin, db)
    password = reset_password(user)
    await db.commit()
    await request.app.state.live.sign_out_user(user.id)
    return TemporaryPasswordOut(user=UserOut.model_validate(user), temporary_password=password)


@router.delete(
    "/{user_id}",
    status_code=204,
    openapi_extra=big("delete_user", "users", "Delete {user_id}'s account"),
)
async def delete(user_id: int, admin: Admin, db: Db, request: Request) -> None:
    """Delete someone's account for good. They're signed out straight away."""
    user = await someone_else(user_id, admin, db)
    forget_avatar(request, user)
    await db.delete(user)
    await db.commit()
    await request.app.state.live.sign_out_user(user_id)
