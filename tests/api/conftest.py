from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.db.session import get_db
from app.main import app
from app.models import Base


@pytest.fixture
async def client(engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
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
async def hotel_id(client, owner):
    result = await client.post(
        "hotels",
        headers=owner,
        json=dict(
            name="Волна",
            city="Казань",
            country="Россия",
            address="Ленина 10",
            description="Парк",
            timezone="Europe/Moscow",
        ),
    )
    assert result.status_code == 201, result.text
    return result.json()["id"]
