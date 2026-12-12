import pytest
from sqlalchemy import func, select

from app.demo import seed
from app.models import Hotel, HotelManager, Room, User


async def test_demo(client, db):
    for _ in range(2):
        await seed(db, "test-pass")
    for model, count in [(User, 3), (Hotel, 2), (HotelManager, 2), (Room, 6)]:
        assert (
            await db.scalar(select(func.count()).select_from(model)) == count
        )
    with pytest.raises(ValueError):
        await seed(db, "other-pass")
    result = await client.post(
        "auth/login", json=dict(login="demo-manager", password="test-pass")
    )
    headers = {"Authorization": "Bearer " + result.json()["access_token"]}
    assert (await client.get("manager/hotels", headers=headers)).json()[
        "total"
    ] == 2
