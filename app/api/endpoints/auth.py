from datetime import UTC, datetime

from fastapi import APIRouter

from app.api.dependencies import DB, Current
from app.models import User
from app.schemas.auth import (
    ChangePassword,
    Login,
    Profile,
    Refresh,
    Register,
    Tokens,
)
from app.services import auth

router = APIRouter(tags=["Учётная запись"])


@router.post("/auth/register", status_code=201)
async def register(data: Register, db: DB) -> Profile:
    return Profile.model_validate(await auth.register(db, data))


@router.post("/auth/login")
async def login(data: Login, db: DB) -> Tokens:
    return await auth.login(db, data)


@router.get("/users/me")
async def profile(db: DB, session: Current) -> Profile:
    return Profile.model_validate(await db.get(User, session.user_id))


@router.post("/auth/refresh")
async def refresh(db: DB, data: Refresh) -> Tokens:
    return await auth.refresh(db, data.refresh_token.get_secret_value())


@router.post("/auth/logout", status_code=204)
async def logout(db: DB, session: Current) -> None:
    session.revoked_at = datetime.now(UTC)
    await db.commit()


@router.patch("/auth/password", status_code=204)
async def change_password(
    db: DB, session: Current, data: ChangePassword
) -> None:
    await auth.change_password(db, session.user_id, data)
