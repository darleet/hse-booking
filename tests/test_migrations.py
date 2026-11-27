from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, inspect, select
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


def rebuild(connection: Connection) -> None:
    config = Config("alembic.ini", attributes={"connection": connection})
    check_schema(connection)
    command.downgrade(config, "base")
    assert inspect(connection).get_table_names() == ["alembic_version"]
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    check_schema(connection)
    command.check(config)


async def test_migrations(engine: AsyncEngine):
    # Внешняя транзакция откатит тестовые изменения схемы
    async with engine.connect() as conn:
        async with conn.begin() as transaction:
            await conn.run_sync(rebuild)
            await transaction.rollback()
