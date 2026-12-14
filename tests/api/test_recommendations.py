from datetime import UTC, datetime

from sqlalchemy import select

from app.models import RoomType, RoomView, User
from tests.conftest import make_room


async def recommendations(client, headers, params):
    result = await client.get(
        "recommendations", headers=headers, params=params
    )
    assert result.status_code == 200, result.text
    return result.json()


def ids(page):
    return [item["id"] for item in page["items"]]


async def test_history_and_pagination(
    client, db, auth, owner, dates, room, other_room
):
    cheap = make_room(room.hotel, room.room_type_id, "203", "1000")
    similar = make_room(room.hotel, room.room_type_id, "204", "4800")
    db.add_all([room, other_room, cheap, similar])
    await db.commit()
    assert ids(await recommendations(client, auth, dates)) == [
        cheap.id,
        room.id,
        *sorted([similar.id, other_room.id]),
    ]

    for headers, viewed in [(auth, other_room), (owner, cheap)]:
        result = await client.get(f"rooms/{viewed.id}", headers=headers)
        assert result.status_code == 200

    first = await recommendations(client, auth, dates | dict(limit=1))
    assert first["total"] == 3 and ids(first) == [similar.id]
    second = await recommendations(
        client, auth, dates | dict(limit=1, offset=1)
    )
    assert ids(second) == [room.id]
    assert ids(await recommendations(client, owner, dates)) == [
        room.id,
        *sorted([similar.id, other_room.id]),
    ]


async def test_similarity(client, db, auth, dates, room, other_hotel):
    other_hotel.city = "Москва"
    category = await db.scalar(select(RoomType.id).filter_by(code="family"))
    same_city = make_room(room.hotel, category, "202", "3499.50")
    same_type = make_room(other_hotel, room.room_type_id, "203", "3499.50")
    half_price = make_room(room.hotel, room.room_type_id, "204", "1749.75")
    half_capacity = make_room(room.hotel, room.room_type_id, "205", "3499.50")
    half_capacity.capacity = 1
    db.add_all([room, same_city, same_type, half_price, half_capacity])
    await db.commit()
    await client.get(f"rooms/{room.id}", headers=auth)

    # Сходство с просмотренным номером: 95, 87.5, 70 и 65
    assert ids(await recommendations(client, auth, dates)) == [
        half_capacity.id,
        half_price.id,
        same_city.id,
        same_type.id,
    ]
    filters = dict(
        country="Россия",
        city="Казань",
        guests_count=2,
        min_price="3499.50",
        max_price="3499.50",
    )
    assert ids(await recommendations(client, auth, dates | filters)) == [
        same_city.id
    ]


async def test_last_twenty_views(client, db, auth, dates, room, other_room):
    cheap = make_room(room.hotel, room.room_type_id, "203", "1000")
    room.price_per_night = cheap.price_per_night
    expensive = make_room(room.hotel, room.room_type_id, "204", "4800")
    user_id = await db.scalar(select(User.id).filter_by(login="guest"))
    now = datetime.now(UTC)
    for seen in [room] + [other_room] * 11 + [cheap] * 9:
        db.add(RoomView(room=seen, user_id=user_id, viewed_at=now))
    db.add(expensive)
    await db.commit()
    page = await recommendations(client, auth, dates)
    assert ids(page) == [expensive.id, room.id]
    assert page["total"] == 2


async def test_unavailable(
    client, db, auth, dates, reservation, room, other_hotel
):
    room.is_active = False
    other_hotel.deleted_at = datetime.now(UTC)
    db.add_all(
        [room, make_room(other_hotel, room.room_type_id, "301", "1000")]
    )
    await db.commit()
    assert (await recommendations(client, auth, dates))["total"] == 0
    await client.delete(f"bookings/{reservation['id']}", headers=auth)
    assert ids(await recommendations(client, auth, dates)) == [
        reservation["room"]["id"]
    ]


async def test_validation(client, auth, dates):
    result = await client.get("recommendations", params=dates)
    assert result.status_code == 401
    for changes in [
        dict(check_in=dates["check_out"]),
        dict(guests_count=0),
        dict(min_price=5000, max_price=1000),
        dict(limit=101),
        dict(offset=-1),
        dict(user_id=1),
    ]:
        result = await client.get(
            "recommendations", headers=auth, params=dates | changes
        )
        assert result.status_code == 422
