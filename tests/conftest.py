from collections.abc import AsyncIterator
from contextlib import AsyncExitStack
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Connection, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    create_async_engine,
)

from app.core.config import PostgresSettings
from app.models import Booking, Hotel, HotelManager, Room, RoomType, User


def upgrade(connection: Connection) -> None:
    config = Config("alembic.ini", attributes={"connection": connection})
    command.upgrade(config, "head")


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def database_url() -> AsyncIterator[URL]:
    url = PostgresSettings().url
    name = f"test_booking_{uuid4().hex}"
    admin = await asyncpg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    async with AsyncExitStack() as cleanup:
        cleanup.push_async_callback(admin.close)
        await admin.execute(f'CREATE DATABASE "{name}"')
        cleanup.push_async_callback(admin.execute, f'DROP DATABASE "{name}"')
        test_url = url.set(database=name)
        bootstrap = create_async_engine(test_url)
        cleanup.push_async_callback(bootstrap.dispose)
        async with bootstrap.begin() as conn:
            await conn.run_sync(upgrade)
        yield test_url


@pytest_asyncio.fixture
async def engine(database_url: URL) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(database_url)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db(engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session


def make_user(login: str) -> User:
    return User(
        login=login, first_name="Иван", last_name="Котов", password_hash="hash"
    )


@pytest.fixture
def guest() -> User:
    return make_user("guest")


def make_hotel(name: str) -> Hotel:
    return Hotel(
        owner=make_user(f"owner-{name}"),
        name=name,
        country="Россия",
        city="Казань",
        address="Набережная, 1",
        description="У реки",
        timezone="Europe/Moscow",
    )


@pytest.fixture
def hotel() -> Hotel:
    return make_hotel("Маяк")


@pytest.fixture
def other_hotel() -> Hotel:
    return make_hotel("Озеро")


@pytest.fixture
def manager(db: AsyncSession, hotel: Hotel) -> User:
    user = make_user("manager")
    user.assignments.append(HotelManager(hotel=hotel))
    db.add(user)
    return user


def make_room(hotel: Hotel, type_id: int, number: str, price: str) -> Room:
    return Room(
        hotel=hotel,
        room_type_id=type_id,
        floor=2,
        number=number,
        capacity=2,
        description="С балконом",
        price_per_night=Decimal(price),
    )


@pytest_asyncio.fixture
async def room(db: AsyncSession, hotel: Hotel) -> Room:
    type_id = await db.scalar(select(RoomType.id).filter_by(code="double"))
    return make_room(hotel, type_id, "201", "3499.50")


@pytest.fixture
def other_room(room: Room) -> Room:
    return make_room(room.hotel, room.room_type_id, "202", "4800.00")


@pytest_asyncio.fixture
async def booking(db: AsyncSession, guest: User, room: Room) -> Booking:
    db.add_all([guest, room])
    await db.flush()
    return Booking(
        user_id=guest.id,
        room_id=room.id,
        price_per_night=room.price_per_night,
        check_in=date(2030, 6, 10),
        check_out=date(2030, 6, 14),
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
