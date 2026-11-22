from contextlib import aclosing

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.db import session


async def test_connection(
    engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(session, "session_factory", factory)

    async with aclosing(session.get_db()) as provider:
        db = await anext(provider)
        assert await db.scalar(text("SELECT 1")) == 1
        assert (
            await db.scalar(text("SELECT current_database()"))
            == engine.url.database
        )

    assert not db.in_transaction()
    assert engine.pool.checkedout() == 0
