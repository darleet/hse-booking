from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.models import Booking, RoomView


async def test_search(client, room_id, hotel_id, owner, room_data, dates):
    path = f"manager/hotels/{hotel_id}/rooms"
    assert (
        await client.post(path, headers=owner, json=room_data)
    ).status_code == 409
    room_data.update(number="102", price_per_night=3000)
    result = await client.post(path, headers=owner, json=room_data)
    assert result.status_code == 201
    result = await client.get(
        "rooms", params={**dates, "limit": 1, "sort": "price_desc"}
    )
    assert result.status_code == 200, result.text
    assert result.json()["total"] == 2
    assert result.json()["items"][0]["number"] == "102"
    params = dict(
        **dates,
        hotel_id=hotel_id,
        room_type_id=room_data["room_type_id"],
        city="Казань",
        country="Россия",
        min_price="2500.50",
        max_price="2500.50",
        guests_count=3,
    )
    result = await client.get("rooms", params=params)
    assert [r["id"] for r in result.json()["items"]] == [room_id]
    for extra in [dict(city="' OR 1=1 --"), dict(guests_count=4)]:
        assert (await client.get("rooms", params=params | extra)).json()[
            "total"
        ] == 0
    for extra in [
        dict(check_in=dates["check_out"]),
        dict(sort="wrong"),
        dict(city="A\x00B"),
        dict(max_price=1),
        dict(guests_count=0),
    ]:
        assert (
            await client.get("rooms", params=params | extra)
        ).status_code == 422


async def test_unknown_room_type(client, owner, hotel_id, room_data, room_id):
    path = f"manager/hotels/{hotel_id}/rooms"
    original = (await client.get(path, headers=owner)).json()
    changes = {"room_type_id": 2**63 - 1, "number": "202"}
    result = await client.post(path, headers=owner, json=room_data | changes)
    assert result.status_code == 422
    result = await client.patch(
        f"manager/rooms/{room_id}", headers=owner, json=changes
    )
    assert result.status_code == 422
    assert (await client.get(path, headers=owner)).json() == original


async def test_boolean_room_fields(
    client, owner, hotel_id, room_data, room_id
):
    path = f"rooms/{room_id}"
    original = (await client.get(path)).json()
    for field in ("floor", "capacity", "room_type_id"):
        result = await client.post(
            f"manager/hotels/{hotel_id}/rooms",
            headers=owner,
            json=room_data | {"number": "202", field: True},
        )
        assert result.status_code == 422
        result = await client.patch(
            f"manager/{path}", headers=owner, json={field: True}
        )
        assert result.status_code == 422
    assert (await client.get(path)).json() == original


async def test_room_access(client, auth, owner, room_id, hotel_id, db, dates):
    path = f"rooms/{room_id}"
    for headers in ({}, auth):
        assert (await client.get(path, headers=headers)).status_code == 200
    assert (await db.scalars(select(RoomView.room_id))).all() == [room_id]
    for headers, status in [(auth, 403), (owner, 200)]:
        response = await client.patch(
            "manager/" + path, json=dict(is_active=False), headers=headers
        )
        assert response.status_code == status
    assert (await client.get(path)).status_code == 404
    assert (await client.get("rooms", params=dates)).json()["total"] == 0
    result = await client.get(
        f"manager/hotels/{hotel_id}/rooms", headers=owner
    )
    assert not result.json()["items"][0]["is_active"]


async def test_disable_booked_room(client, owner, auth, reservation):
    room = reservation["room"]
    path = f"rooms/{room['id']}"
    booking = f"bookings/{reservation['id']}"
    changes = {"is_active": False, "price_per_night": 5000}
    for status in ("pending", "confirmed"):
        if status == "confirmed":
            result = await client.patch(
                f"manager/{booking}", headers=owner, json={"status": status}
            )
            assert result.status_code == 200
        result = await client.patch(
            f"manager/{path}", headers=owner, json=changes
        )
        assert result.status_code == 409
        assert (await client.get(path)).json() == room
        assert (await client.get(booking, headers=auth)).json()[
            "status"
        ] == status

    assert (await client.delete(booking, headers=auth)).status_code == 204
    result = await client.patch(f"manager/{path}", headers=owner, json=changes)
    assert result.status_code == 200 and not result.json()["is_active"]


async def test_disable_on_checkout(client, owner, reservation, db):
    room = reservation["room"]
    result = await client.patch(
        f"manager/bookings/{reservation['id']}",
        headers=owner,
        json={"status": "confirmed"},
    )
    assert result.status_code == 200
    booking = await db.get(Booking, reservation["id"])
    today = datetime.now(ZoneInfo(room["hotel"]["timezone"])).date()
    booking.check_in = today - timedelta(days=1)
    booking.check_out = today
    await db.commit()
    result = await client.patch(
        f"manager/rooms/{room['id']}", headers=owner, json={"is_active": False}
    )
    assert result.status_code == 200 and not result.json()["is_active"]
