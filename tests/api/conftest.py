from collections.abc import AsyncIterator
from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.session import get_db
from app.main import app
from app.models import Base
from app.services import events


@pytest.fixture
async def client(
    engine: AsyncEngine, monkeypatch
) -> AsyncIterator[AsyncClient]:
    monkeypatch.setattr(events, "redis", None)

    async def test_db():
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test/api/v1/"
        ) as http:
            yield http
    finally:
        app.dependency_overrides.pop(get_db)
        async with engine.begin() as conn:
            for table in reversed(Base.metadata.sorted_tables):
                if table.name != "room_types":
                    await conn.execute(table.delete())


async def sign_in(client, login, password="test-pass"):
    credentials = {"login": login, "password": password}
    result = await client.post(
        "auth/register",
        json={**credentials, "first_name": "Иван", "last_name": "Котов"},
    )
    assert result.status_code == 201, result.text
    tokens = await client.post("auth/login", json=credentials)
    assert tokens.status_code == 200, tokens.text
    return {"Authorization": "Bearer " + tokens.json()["access_token"]}


@pytest.fixture
async def auth(client):
    return await sign_in(client, "guest")


@pytest.fixture
async def owner(client):
    return await sign_in(client, "owner")


@pytest.fixture
def hotel_data():
    return dict(
        name="Волна",
        city="Казань",
        country="Россия",
        address="Ленина 10",
        description="Парк",
        timezone="Europe/Moscow",
    )


@pytest.fixture
async def hotel_id(client, owner, hotel_data):
    result = await client.post("hotels", headers=owner, json=hotel_data)
    assert result.status_code == 201, result.text
    return result.json()["id"]


@pytest.fixture
async def room_data(client):
    types = (await client.get("room-types")).json()["items"]
    return dict(
        number="101",
        room_type_id=types[0]["id"],
        floor=1,
        capacity=3,
        price_per_night="2500.50",
        description="С балконом",
    )


@pytest.fixture
async def room_id(client, owner, hotel_id, room_data):
    result = await client.post(
        f"manager/hotels/{hotel_id}/rooms", json=room_data, headers=owner
    )
    assert result.status_code == 201, result.text
    return result.json()["id"]


@pytest.fixture
def dates():
    start = date.today() + timedelta(days=10)
    return dict(
        check_in=start.isoformat(),
        check_out=(start + timedelta(days=3)).isoformat(),
    )


@pytest.fixture
def request_data(room_id, dates):
    return dict(**dates, room_id=room_id, guests_count=2)


@pytest.fixture
async def reservation(client, auth, request_data):
    result = await client.post("bookings", headers=auth, json=request_data)
    assert result.status_code == 201, result.text
    return result.json()
