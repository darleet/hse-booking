from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import UserSession
from app.services.auth import authenticate, unauthorized

DB = Annotated[AsyncSession, Depends(get_db)]


async def optional_session(
    db: DB,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(HTTPBearer(auto_error=False)),
    ],
) -> UserSession | None:
    if credentials:
        return await authenticate(db, credentials.credentials)
    return None


OptionalSession = Annotated[UserSession | None, Depends(optional_session)]


async def require_session(session: OptionalSession) -> UserSession:
    if not session:
        raise unauthorized()
    return session


Current = Annotated[UserSession, Depends(require_session)]
