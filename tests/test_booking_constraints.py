import asyncio
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, BookingStatus, Hotel, Room, User


def stay(original: Booking, start: int, end: int) -> Booking:
    return Booking(
        user_id=original.user_id,
        room_id=original.room_id,
        check_in=date(2030, 6, start),
        check_out=date(2030, 6, end),
        price_per_night=original.price_per_night,
        expires_at=original.expires_at,
    )


@pytest.mark.parametrize("confirmed", [False, True])
@pytest.mark.parametrize(
    ("start", "end"), [(10, 14), (9, 11), (13, 16), (11, 12), (9, 15)]
)
async def test_conflict(db, booking, manager, confirmed, start, end):
    if confirmed:
        booking.status = BookingStatus.CONFIRMED
        booking.manager = manager
        booking.decided_at = datetime.now(UTC)
    db.add(booking)
    await db.flush()
    with pytest.raises(IntegrityError, match="ex_bookings_room_dates"):
        async with db.begin_nested():
            db.add(stay(booking, start, end))
            await db.flush()
    query = select(Booking.id).filter_by(room_id=booking.room_id)
    assert (await db.scalars(query)).one() == booking.id


@pytest.mark.parametrize(
    "status",
    [BookingStatus.REJECTED, BookingStatus.EXPIRED, BookingStatus.CANCELLED],
)
async def test_release(db, booking, manager, status):
    db.add(booking)
    await db.flush()
    booking.status = status
    if status == BookingStatus.REJECTED:
        booking.manager = manager
        booking.decided_at = datetime.now(UTC)
    await db.flush()
    replacement = stay(booking, 10, 14)
    db.add(replacement)
    await db.flush()
    assert replacement.id != booking.id


async def test_adjacent_dates_and_edit(db, booking):
    before = stay(booking, 9, 10)
    after = stay(booking, 14, 15)
    db.add_all([before, booking, after])
    await db.flush()
    with pytest.raises(IntegrityError, match="ex_bookings_room_dates"):
        async with db.begin_nested():
            booking.check_out = after.check_out
            await db.flush()
    await db.refresh(booking)
    assert booking.check_in == before.check_out
    assert booking.check_out == after.check_in


async def test_different_rooms(db, booking, other_room):
    other = stay(booking, 10, 14)
    other.room = other_room
    db.add_all([booking, other])
    await db.flush()
    assert booking.room_id != other.room_id


@pytest.fixture
async def race_booking(db, booking, room):
    # Обе сессии должны видеть гостя и номер до первой заявки
    await db.commit()
    user_id, owner_id = booking.user_id, room.hotel.owner_id
    room_id, hotel_id = room.id, room.hotel_id
    yield booking
    await db.rollback()
    async with db.begin():
        await db.execute(delete(Booking).where(Booking.room_id == room_id))
        await db.execute(delete(Room).where(Room.id == room_id))
        await db.execute(delete(Hotel).where(Hotel.id == hotel_id))
        await db.execute(delete(User).where(User.id.in_([user_id, owner_id])))


async def finish_first(db, pid: int, commit: bool) -> None:
    # Первая транзакция завершается только после блокировки второй
    blocked = text("SELECT pg_backend_pid() = ANY(pg_blocking_pids(:pid))")
    async with asyncio.timeout(5):
        while not await db.scalar(blocked, {"pid": pid}):
            await asyncio.sleep(0.01)
    if commit:
        await db.commit()
    else:
        await db.rollback()


@pytest.mark.parametrize("commit_first", [True, False])
async def test_racing_requests(engine, db, race_booking, commit_first):
    first = race_booking
    alternative = stay(first, 11, 15)
    db.add(first)
    await db.flush()

    async with AsyncSession(engine, expire_on_commit=False) as second:
        pid = await second.scalar(text("SELECT pg_backend_pid()"))
        second.add(alternative)
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(finish_first(db, pid, commit_first))
            if commit_first:
                with pytest.raises(
                    IntegrityError, match="ex_bookings_room_dates"
                ):
                    await second.commit()
            else:
                await second.commit()

    winner = first if commit_first else alternative
    query = select(Booking.id).filter_by(room_id=winner.room_id)
    assert (await db.scalars(query)).one() == winner.id
