import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.models import Base, RoomType


def check_schema(connection: Connection) -> None:
    names = set(inspect(connection).get_table_names()) - {"alembic_version"}
    assert names == set(Base.metadata.tables)
    assert len(names) == 8
    codes = connection.scalars(select(RoomType.code))
    assert sorted(codes) == [
        "apartment",
        "double",
        "family",
        "single",
        "studio",
        "suite",
        "triple",
        "twin",
    ]


def rebuild(connection: Connection, target: str) -> None:
    config = Config("alembic.ini", attributes={"connection": connection})
    extension = text("SELECT 1 FROM pg_extension WHERE extname = 'btree_gist'")
    constraint = text("""
        SELECT pg_get_constraintdef(oid) FROM pg_constraint
        WHERE conrelid = to_regclass('bookings')
          AND conname = 'ex_bookings_room_dates'
    """)
    check_schema(connection)
    original = connection.scalar(constraint)
    assert "EXCLUDE USING gist" in original

    command.downgrade(config, target)
    assert connection.scalar(extension) is None
    assert connection.scalar(constraint) is None
    if target == "base":
        assert inspect(connection).get_table_names() == ["alembic_version"]
    else:
        check_schema(connection)

    command.upgrade(config, "head")
    command.upgrade(config, "head")
    assert connection.scalar(extension) == 1
    assert connection.scalar(constraint) == original
    check_schema(connection)
    command.check(config)


@pytest.mark.parametrize("target", ["001", "base"])
async def test_migrations(engine: AsyncEngine, target: str):
    # Внешняя транзакция откатит тестовые изменения схемы
    async with engine.connect() as conn:
        async with conn.begin() as transaction:
            await conn.run_sync(rebuild, target)
            await transaction.rollback()
