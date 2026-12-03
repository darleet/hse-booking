import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException
from pwdlib import PasswordHash
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import AuthSettings
from app.models import User, UserSession
from app.schemas.auth import ChangePassword, Login, Register, Tokens

passwords = PasswordHash.recommended()
key = AuthSettings().jwt_secret.get_secret_value()


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Требуется вход", headers={"WWW-Authenticate": "Bearer"}
    )


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def register(db: AsyncSession, data: Register) -> User:
    password_hash = await asyncio.to_thread(
        passwords.hash, data.password.get_secret_value()
    )
    user = User(
        **data.model_dump(exclude={"password"}), password_hash=password_hash
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Логин занят") from exc
    return user


async def issue_tokens(db: AsyncSession, session: UserSession) -> Tokens:
    refresh = secrets.token_urlsafe(48)
    session.token_hash = digest(refresh)
    await db.flush()
    access = jwt.encode(
        {
            "sub": str(session.user_id),
            "sid": session.id,
            "exp": datetime.now(UTC) + timedelta(minutes=15),
            "jti": secrets.token_hex(16),
        },
        key,
        algorithm="HS256",
    )
    await db.commit()
    return Tokens(access_token=access, refresh_token=refresh)


async def login(db: AsyncSession, data: Login) -> Tokens:
    user = await db.scalar(
        select(User).filter_by(login=data.login).with_for_update()
    )
    if not user or not await asyncio.to_thread(
        passwords.verify, data.password.get_secret_value(), user.password_hash
    ):
        raise unauthorized()
    session = UserSession(
        user_id=user.id, expires_at=datetime.now(UTC) + timedelta(days=30)
    )
    db.add(session)
    return await issue_tokens(db, session)


async def authenticate(db: AsyncSession, token: str) -> UserSession:
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "sid"]},
        )
    except jwt.InvalidTokenError as exc:
        raise unauthorized() from exc
    session = await db.get(UserSession, claims["sid"])
    if (
        not session
        or str(session.user_id) != claims["sub"]
        or session.revoked_at
        or session.expires_at <= datetime.now(UTC)
    ):
        raise unauthorized()
    return session


async def refresh(db: AsyncSession, token: str) -> Tokens:
    session = await db.scalar(
        select(UserSession)
        .filter_by(token_hash=digest(token), revoked_at=None)
        .with_for_update()
    )
    if not session or session.expires_at <= datetime.now(UTC):
        raise unauthorized()
    return await issue_tokens(db, session)


async def change_password(
    db: AsyncSession, user_id: int, data: ChangePassword
) -> None:
    user = await db.get(User, user_id, with_for_update=True)
    if not await asyncio.to_thread(
        passwords.verify,
        data.current_password.get_secret_value(),
        user.password_hash,
    ):
        raise unauthorized()
    user.password_hash = await asyncio.to_thread(
        passwords.hash, data.new_password.get_secret_value()
    )
    await db.execute(
        update(UserSession)
        .filter_by(user_id=user_id, revoked_at=None)
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
