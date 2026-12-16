from datetime import UTC, date, datetime, time, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from app.models import Booking, BookingStatus
from app.services import events
from app.services.bookings import deadline
from app.workers.booking_expiration import expire


def test_local_deadline(hotel):
    now = datetime(2030, 1, 1, 10, tzinfo=UTC)
    assert deadline(date(2030, 1, 1), hotel, now) == now + timedelta(hours=1)
    assert deadline(date(2030, 1, 2), hotel, now) == now + timedelta(days=1)


async def make_due(db, booking_id):
    now = datetime.now(UTC)
    await db.execute(
        update(Booking)
        .where(Booking.id == booking_id)
        .values(
            created_at=now - timedelta(days=2),
            expires_at=now - timedelta(seconds=1),
        )
    )
    await db.commit()


async def test_disable_after_deadline(client, owner, reservation, db):
    await make_due(db, reservation["id"])
    result = await client.patch(
        f"manager/rooms/{reservation['room']['id']}",
        headers=owner,
        json={"is_active": False},
    )
    assert result.status_code == 200 and not result.json()["is_active"]


async def test_missed_timer(
    client, reservation, auth, request_data, db, owner, dates
):
    booking_id = reservation["id"]
    assert (await client.get("rooms", params=dates)).json()["total"] == 0
    await make_due(db, booking_id)
    available = await client.get("rooms", params=dates)
    assert available.json()["items"] == [reservation["room"]]
    path = f"manager/bookings/{booking_id}"
    assert (
        await client.patch(path, headers=owner, json=dict(status="confirmed"))
    ).status_code == 409
    assert (await client.get("bookings?status=expired", headers=auth)).json()[
        "total"
    ] == 1
    assert (
        await client.post("bookings", headers=auth, json=request_data)
    ).status_code == 201
    assert (await db.get(Booking, booking_id)).status == BookingStatus.EXPIRED


async def test_timer_rechecks_deadline(
    client, request_data, auth, monkeypatch, db
):
    redis = AsyncMock()
    monkeypatch.setattr(events, "redis", redis)
    result = await client.post("bookings", headers=auth, json=request_data)
    booking_id = result.json()["id"]
    redis.set.assert_awaited_once()
    assert redis.publish.await_args.args[0] == "booking.created"
    await expire(db, booking_id)
    assert redis.publish.await_count == 1
    await make_due(db, booking_id)
    await expire(db)
    await expire(db, booking_id)
    assert redis.publish.await_count == 2
    assert redis.publish.await_args.args[0] == "booking.expired"
    assert (await db.get(Booking, booking_id)).status == BookingStatus.EXPIRED


@pytest.mark.parametrize("delta, status", [(-1, 200), (0, 409)])
async def test_confirmation_deadline(
    client, db, reservation, owner, delta, status
):
    end = datetime.fromisoformat(reservation["expires_at"])
    path = f"manager/bookings/{reservation['id']}"
    with patch("app.services.bookings.datetime", wraps=datetime) as clock:
        clock.now.return_value = end + timedelta(microseconds=delta)
        result = await client.patch(
            path, headers=owner, json={"status": "confirmed"}
        )
    assert result.status_code == status
    booking = await db.get(Booking, reservation["id"])
    if delta < 0:
        assert booking.status == BookingStatus.CONFIRMED
        assert booking.decided_at == end - timedelta(microseconds=1)
    else:
        assert booking.decided_by is booking.decided_at is None


@pytest.mark.parametrize("minutes", [0, 1])
async def test_check_in_cutoff(client, auth, owner, reservation, minutes):
    path = f"bookings/{reservation['id']}"
    confirmed = await client.patch(
        f"manager/{path}", headers=owner, json={"status": "confirmed"}
    )
    assert confirmed.status_code == 200
    day = date.fromisoformat(reservation["check_in"])
    zone = ZoneInfo(reservation["room"]["hotel"]["timezone"])
    start = datetime.combine(day, time(14), zone).astimezone(UTC)
    with patch("app.services.bookings.datetime", wraps=datetime) as clock:
        clock.now.return_value = start + timedelta(minutes=minutes)
        result = await client.patch(
            path, headers=auth, json={"guests_count": 1}
        )
        assert result.status_code == 409
        assert (await client.delete(path, headers=auth)).status_code == 409
    assert (await client.get(path, headers=auth)).json() == confirmed.json()
