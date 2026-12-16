import asyncio

from app.models import Room
from tests.api.conftest import sign_in


async def test_confirmation(client, auth, owner, reservation, hotel_id, dates):
    manager = await sign_in(client, "manager")
    path = f"bookings/{reservation['id']}"
    url = "manager/" + path
    decision = dict(status="confirmed")
    assert (await client.get(url, headers=manager)).status_code == 404
    assert (
        await client.patch(url, headers=manager, json=decision)
    ).status_code == 404
    await client.post(
        f"manager/hotels/{hotel_id}/managers",
        json={"login": "manager"},
        headers=owner,
    )
    result = await client.get(
        "manager/bookings?status=pending", headers=manager
    )
    assert result.json()["items"] == [reservation]
    assert (await client.get(url, headers=manager)).json() == reservation
    confirmed = (
        await client.patch(url, headers=manager, json=decision)
    ).json()
    assert confirmed["status"] == "confirmed" and confirmed["decided_by"]
    assert (
        await client.patch(path, headers=auth, json=dates)
    ).json() == confirmed
    edited = (
        await client.patch(path, headers=auth, json=dict(guests_count=1))
    ).json()
    assert edited["status"] == "pending"
    assert edited["decided_by"] is edited["decided_at"] is None
    assert edited["expires_at"] > reservation["expires_at"]
    result = await client.patch(
        url, headers=owner, json=dict(status="rejected")
    )
    assert result.json()["status"] == "rejected"
    assert (await client.get("rooms", params=dates)).json()["total"] == 1


async def test_concurrent_decisions(client, owner, reservation):
    path = f"manager/bookings/{reservation['id']}"
    results = await asyncio.gather(
        *(
            client.patch(path, headers=owner, json=dict(status=s))
            for s in ("confirmed", "rejected")
        )
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    assert (await client.get(path, headers=owner)).json() == next(
        r.json() for r in results if r.is_success
    )


async def test_self_confirmation(client, owner, request_data):
    result = await client.post("bookings", headers=owner, json=request_data)
    path = f"manager/bookings/{result.json()['id']}"
    assert (
        await client.patch(path, headers=owner, json=dict(status="confirmed"))
    ).status_code == 403


async def test_decision_for_inactive_room(client, owner, reservation, db):
    # До запрета отключения в базе могли остаться такие заявки
    room = await db.get(Room, reservation["room"]["id"])
    room.is_active = False
    await db.commit()
    path = f"manager/bookings/{reservation['id']}"
    for status, expected in [("confirmed", 409), ("rejected", 200)]:
        result = await client.patch(
            path, headers=owner, json={"status": status}
        )
        assert result.status_code == expected
