from fastapi import APIRouter

from app.api.dependencies import DB, Current
from app.models import User
from app.schemas.auth import Login, Profile, Register, Tokens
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
