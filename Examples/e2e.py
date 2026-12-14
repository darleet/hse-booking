"""Запуск на отдельной БД: uv run python Examples/e2e.py [URL сервиса]"""

import asyncio
import secrets
import sys
from datetime import date, timedelta

from httpx import AsyncClient


async def request(client, method, path, headers=None, **kwargs):
    response = await client.request(method, path, headers=headers, **kwargs)
    response.raise_for_status()
    if response.content:
        return response.json()


async def register(client):
    credentials = dict(
        login=secrets.token_hex(10), password=secrets.token_urlsafe(16)
    )
    user = await request(
        client,
        "POST",
        "auth/register",
        json=dict(**credentials, first_name="Иван", last_name="Павлов"),
    )
    tokens = await request(client, "POST", "auth/login", json=credentials)
    return user, {"Authorization": "Bearer " + tokens["access_token"]}


async def setup_hotel(client, owner):
    hotel = await request(
        client,
        "POST",
        "hotels",
        owner,
        json=dict(
            name="Парус",
            description="У моря",
            country="Россия",
            city="Сочи",
            address="Морская, 1",
            timezone="Europe/Moscow",
        ),
    )
    types = await request(client, "GET", "room-types")
    category = next(t for t in types["items"] if t["code"] == "double")
    return await add_room(
        client, owner, hotel["id"], category["id"], "101", 3500
    )


async def add_room(client, owner, hotel_id, type_id, number, price):
    return await request(
        client,
        "POST",
        f"manager/hotels/{hotel_id}/rooms",
        owner,
        json=dict(
            number=number,
            floor=1,
            capacity=2,
            room_type_id=type_id,
            price_per_night=price,
            description="С балконом",
        ),
    )


async def confirm(client, manager, path):
    result = await request(
        client,
        "PATCH",
        "manager/" + path,
        manager,
        json={"status": "confirmed"},
    )
    assert result["status"] == "confirmed"
    return result


async def book(client, by_category):
    _, owner = await register(client)
    room = await setup_hotel(client, owner)
    hotel_id = room["hotel"]["id"]
    guest, auth = await register(client)
    start = date.today() + timedelta(days=7)
    dates = dict(
        check_in=start.isoformat(),
        check_out=(start + timedelta(days=2)).isoformat(),
    )
    category = dict(hotel_id=hotel_id, room_type_id=room["room_type"]["id"])
    query = dict(
        **dates, **category, city="Сочи", guests_count=1, max_price=3500
    )
    invalid = await client.get("rooms", params=query | {"city": "А\x00Б"})
    assert invalid.status_code == 422
    available = await request(client, "GET", "rooms", params=query)
    assert available["items"] == [room]
    target = category if by_category else dict(room_id=room["id"])
    booking = await request(
        client,
        "POST",
        "bookings",
        auth,
        json=dict(**dates, **target, guests_count=1),
    )
    assert booking["user_id"] == guest["id"]
    assert booking["room"] == room and booking["status"] == "pending"
    assert (await request(client, "GET", "rooms", params=query))["total"] == 0
    return owner, auth, room, f"bookings/{booking['id']}"


async def exact_room(client):
    owner, auth, _, path = await book(client, False)
    confirmed = await confirm(client, owner, path)
    assert confirmed["total_price"] == "7000.00"
    assert await request(client, "GET", path, auth) == confirmed
    mine = await request(
        client, "GET", "bookings", auth, params={"status": "confirmed"}
    )
    assert mine["items"] == [confirmed]


async def change_booking(client):
    owner, auth, room, path = await book(client, True)
    manager, headers = await register(client)
    hotel_id = room["hotel"]["id"]
    await request(
        client,
        "POST",
        f"manager/hotels/{hotel_id}/managers",
        owner,
        json={"login": manager["login"]},
    )
    first = await confirm(client, headers, path)
    assert first["decided_by"] == manager["id"]
    await request(
        client,
        "PATCH",
        f"manager/rooms/{room['id']}",
        headers,
        json=dict(price_per_night=4500),
    )
    second = await request(
        client, "PATCH", path, auth, json=dict(guests_count=2)
    )
    assert second["status"] == "pending" and second["total_price"] == "7000.00"
    await confirm(client, headers, path)
    end = date.fromisoformat(first["check_out"]) + timedelta(days=1)
    third = await request(
        client, "PATCH", path, auth, json=dict(check_out=end.isoformat())
    )
    assert third["status"] == "pending" and third["total_price"] == "13500.00"
    await confirm(client, headers, path)
    await request(client, "DELETE", path, auth)
    assert (await request(client, "GET", path, auth))["status"] == "cancelled"
    params = dict(
        hotel_id=hotel_id,
        check_in=third["check_in"],
        check_out=third["check_out"],
    )
    assert (await request(client, "GET", "rooms", params=params))["total"] == 1


async def recommended_room(client):
    _, owner = await register(client)
    _, auth = await register(client)
    viewed = await setup_hotel(client, owner)
    hotel_id = viewed["hotel"]["id"]
    type_id = viewed["room_type"]["id"]
    cheap = await add_room(client, owner, hotel_id, type_id, "102", 1500)
    similar = await add_room(client, owner, hotel_id, type_id, "103", 3600)
    start = date.today() + timedelta(days=7)
    stay = dict(
        check_in=start.isoformat(),
        check_out=(start + timedelta(days=2)).isoformat(),
        guests_count=2,
    )
    params = dict(**stay, hotel_id=hotel_id)
    before = await request(
        client, "GET", "recommendations", auth, params=params
    )
    assert before["items"][0] == cheap
    await request(client, "GET", f"rooms/{viewed['id']}", auth)
    after = await request(
        client, "GET", "recommendations", auth, params=params
    )
    assert after["items"] == [similar, cheap]
    booking = await request(
        client,
        "POST",
        "bookings",
        auth,
        json=dict(**stay, room_id=after["items"][0]["id"]),
    )
    assert booking["room"] == similar and booking["total_price"] == "7200.00"
    await confirm(client, owner, f"bookings/{booking['id']}")
    remaining = await request(
        client, "GET", "recommendations", auth, params=params
    )
    assert remaining["items"] == [cheap]


async def main(url):
    async with AsyncClient(
        base_url=url.rstrip("/") + "/api/v1/", timeout=15
    ) as client:
        for scenario in (exact_room, change_booking, recommended_room):
            await scenario(client)
            print(scenario.__name__, "OK")


if __name__ == "__main__":
    asyncio.run(
        main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000")
    )
