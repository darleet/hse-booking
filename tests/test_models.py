from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from app.models import BookingStatus, HotelManager, Room, RoomView, UserSession


async def test_unique_login(db, guest, manager):
    manager.login = guest.login
    db.add(guest)
    with pytest.raises(IntegrityError, match="uq_users_login"):
        await db.flush()


def make_session(token: str) -> UserSession:
    return UserSession(
        token_hash=token, expires_at=datetime.now(UTC) + timedelta(days=1)
    )


async def test_sessions_revoked_independently(db, guest):
    guest.sessions = [make_session("first"), make_session("second")]
    db.add(guest)
    await db.flush()
    guest.sessions[0].revoked_at = datetime.now(UTC)
    active = select(UserSession.token_hash).filter_by(
        user_id=guest.id, revoked_at=None
    )
    assert (await db.scalars(active)).all() == ["second"]


async def test_unique_token_hash(db, guest):
    guest.sessions = [make_session("same"), make_session("same")]
    db.add(guest)
    with pytest.raises(IntegrityError, match="uq_sessions_token_hash"):
        await db.flush()


async def test_manager_assignments(db, guest, manager, hotel, other_hotel):
    manager.assignments.append(HotelManager(hotel=other_hotel))
    guest.assignments.append(HotelManager(hotel=hotel))
    db.add(guest)
    assert await db.scalar(select(func.count()).select_from(HotelManager)) == 3
    with pytest.raises(IntegrityError, match="pk_hotel_managers"):
        await db.execute(
            insert(HotelManager),
            [{"user_id": manager.id, "hotel_id": hotel.id}],
        )


async def test_number_unique_within_hotel(db, room, other_room):
    other_room.number = room.number
    db.add_all([room, other_room])
    with pytest.raises(IntegrityError, match="uq_rooms_hotel_id_number"):
        await db.flush()


async def test_same_number_in_different_hotels(
    db, room, other_room, other_hotel
):
    other_room.hotel = other_hotel
    other_room.number = room.number
    db.add_all([room, other_room])
    await db.flush()
    assert room.hotel_id != other_room.hotel_id


async def test_individual_rates(db, room, other_room):
    db.add_all([room, other_room])
    await db.flush()
    rates = (
        select(Room.price_per_night)
        .filter_by(
            hotel_id=room.hotel_id,
            room_type_id=room.room_type_id,
            is_active=True,
        )
        .order_by(Room.price_per_night)
    )
    assert (await db.scalars(rates)).all() == [
        Decimal("3499.50"),
        Decimal("4800.00"),
    ]


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("room_type_id", -1, "fk_rooms_room_type_id"),
        ("capacity", 0, "ck_rooms_capacity"),
        ("capacity", -1, "ck_rooms_capacity"),
        ("price_per_night", 0, "ck_rooms_price"),
        ("price_per_night", -1, "ck_rooms_price"),
        ("price_per_night", Decimal("NaN"), "ck_rooms_price"),
    ],
)
async def test_invalid_room(db, room, field, value, constraint):
    setattr(room, field, value)
    db.add(room)
    with pytest.raises(IntegrityError, match=constraint):
        await db.flush()


async def test_repeat_views(db, guest, room):
    db.add_all([RoomView(user=guest, room=room) for _ in range(2)])
    await db.flush()
    query = select(RoomView).filter_by(user_id=guest.id, room_id=room.id)
    first, second = (await db.scalars(query)).all()
    assert first.id != second.id
    assert first.viewed_at.tzinfo is not None


async def test_booking_keeps_original_rate(db, booking, room):
    db.add(booking)
    await db.flush()
    room.price_per_night = Decimal("5600.00")
    await db.flush()
    await db.refresh(booking)
    assert booking.status == BookingStatus.PENDING
    assert booking.price_per_night == Decimal("3499.50")


@pytest.mark.parametrize(
    ("field", "value", "constraint"),
    [
        ("check_out", date(2030, 6, 9), "ck_bookings_dates"),
        ("check_out", date(2030, 6, 10), "ck_bookings_dates"),
        ("price_per_night", -1, "ck_bookings_price"),
        ("price_per_night", Decimal("NaN"), "ck_bookings_price"),
        ("expires_at", datetime(2000, 1, 1, tzinfo=UTC), "ck_bookings_expiry"),
        ("status", "missing", "ck_bookings_status"),
        ("status", "confirmed", "ck_bookings_decision_status"),
        ("status", "rejected", "ck_bookings_decision_status"),
        ("decided_at", datetime.now(UTC), "ck_bookings_decision_pair"),
    ],
)
async def test_invalid_booking(db, booking, field, value, constraint):
    setattr(booking, field, value)
    db.add(booking)
    with pytest.raises(IntegrityError, match=constraint):
        await db.flush()


@pytest.mark.parametrize(
    "status", [BookingStatus.EXPIRED, BookingStatus.PENDING]
)
async def test_undecided_status_rejects_manager(db, booking, manager, status):
    booking.status = status
    booking.manager = manager
    booking.decided_at = datetime.now(UTC)
    db.add(booking)
    with pytest.raises(IntegrityError, match="ck_bookings_decision_status"):
        await db.flush()


async def test_cancelled_booking_retains_decision(db, booking, manager, guest):
    booking.status = BookingStatus.CONFIRMED
    booking.manager = manager
    booking.decided_at = datetime.now(UTC)
    db.add(booking)
    await db.flush()
    booking.status = BookingStatus.CANCELLED
    await db.flush()
    await db.refresh(booking)
    assert (booking.user_id, booking.decided_by) == (guest.id, manager.id)
