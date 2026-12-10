from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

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


async def test_missed_timer(
    client, reservation, auth, request_data, db, owner
):
    booking_id = reservation["id"]
    await make_due(db, booking_id)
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
