import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import Booking


async def test_booking(
    client, auth, owner, reservation, dates, hotel_id, room_id
):
    assert reservation["total_price"] == "7501.50"
    assert reservation["status"] == "pending"
    delta = datetime.fromisoformat(reservation["expires_at"]) - datetime.now(
        UTC
    )
    assert timedelta(hours=23, minutes=59) < delta <= timedelta(days=1)
    assert (await client.get("rooms", params=dates)).json()["total"] == 0
    path = f"bookings/{reservation['id']}"
    assert (await client.get(path, headers=auth)).json() == reservation
    assert (await client.get(path, headers=owner)).status_code == 404
    assert (await client.get("bookings", headers=owner)).json()["total"] == 0
    params = dict(hotel_id=hotel_id, status="pending", **dates)
    result = await client.get("bookings", headers=auth, params=params)
    assert result.json()["items"] == [reservation]
    result = await client.patch(
        f"manager/rooms/{room_id}", headers=owner, json={"capacity": 1}
    )
    assert result.status_code == 409
    assert (
        await client.delete(f"manager/hotels/{hotel_id}", headers=owner)
    ).status_code == 409


async def test_selection(
    client, auth, hotel_id, owner, room_data, room_id, dates
):
    second = await client.post(
        f"manager/hotels/{hotel_id}/rooms",
        headers=owner,
        json=room_data | dict(number="202", price_per_night=3000),
    )
    data = dict(
        **dates,
        guests_count=1,
        hotel_id=hotel_id,
        room_type_id=room_data["room_type_id"],
    )
    results = await asyncio.gather(
        *(client.post("bookings", headers=auth, json=data) for _ in range(3))
    )
    assert sorted(r.status_code for r in results) == [201, 201, 409]
    assert {r.json()["room"]["id"] for r in results if r.is_success} == {
        room_id,
        second.json()["id"],
    }


async def test_invalid_booking(client, auth, request_data, db):
    for changes, status in [
        (dict(hotel_id=1), 422),
        (dict(price_per_night=10), 422),
        (dict(guests_count=4), 409),
        (dict(check_in="2000-01-01"), 422),
    ]:
        result = await client.post(
            "bookings", headers=auth, json=request_data | changes
        )
        assert result.status_code == status
    assert await db.scalar(select(Booking)) is None
