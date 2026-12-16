from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from app.models import Booking, Hotel, Room
from app.models import BookingStatus as Status
from app.schemas.booking import BookingCreate, BookingFilter, BookingPatch
from app.schemas.room import Stay
from app.services import events
from app.services.common import apply_changes
from app.services.hotels import get_hotel, managed_by
from app.services.rooms import CHECK_IN, available, hotel_for_room


def arrival(day: date, hotel: Hotel) -> datetime:
    return datetime.combine(
        day, CHECK_IN, ZoneInfo(hotel.timezone)
    ).astimezone(UTC)


def deadline(day: date, hotel: Hotel, now: datetime) -> datetime:
    start = arrival(day, hotel)
    if start <= now:
        raise HTTPException(422, "Время заезда уже прошло")
    return min(now + timedelta(days=1), start)


def expired(now: datetime):
    return (Booking.status == Status.PENDING) & (Booking.expires_at <= now)


def expire_due(now: datetime):
    return update(Booking).where(expired(now)).values(status=Status.EXPIRED)


def bookings():
    room = contains_eager(Booking.room)
    return (
        select(Booking)
        .join(Room)
        .join(Hotel)
        .options(
            room.contains_eager(Room.hotel), room.joinedload(Room.room_type)
        )
    )


def filtered(query, params: BookingFilter):
    if params.status:
        status = case(
            (expired(datetime.now(UTC)), Status.EXPIRED.value),
            else_=Booking.status,
        )
        query = query.where(status == params.status)
    if params.hotel_id:
        query = query.where(Room.hotel_id == params.hotel_id)
    if params.check_in:
        query = query.where(Booking.check_out > params.check_in)
    if params.check_out:
        query = query.where(Booking.check_in < params.check_out)
    return query.order_by(Booking.created_at.desc(), Booking.id.desc())


async def detail(db: AsyncSession, query, booking_id: int) -> Booking:
    booking = await db.scalar(query.where(Booking.id == booking_id))
    if not booking:
        raise HTTPException(404, "Бронь не найдена")
    return booking


async def save(db: AsyncSession, booking: Booking, action: str) -> Booking:
    expired_ids = []
    if action in ("created", "updated"):
        statement = expire_due(datetime.now(UTC)).where(
            Booking.room_id == booking.room_id, Booking.id != booking.id
        )
        with db.no_autoflush:
            expired_ids = (
                await db.scalars(statement.returning(Booking.id))
            ).all()
    db.add(booking)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if exc.orig.sqlstate == "23P01":
            raise HTTPException(409, "Номер уже занят") from exc
        raise
    result = await detail(
        db, bookings().execution_options(populate_existing=True), booking.id
    )
    await db.commit()
    for item in expired_ids:
        await events.notify(item, "expired")
    timer = result.expires_at if result.status == Status.PENDING else None
    await events.notify(result.id, action, timer)
    return result


async def create(
    db: AsyncSession, data: BookingCreate, user_id: int
) -> Booking:
    hotel_id = data.hotel_id or await hotel_for_room(db, data.room_id)
    # Выбор свободного номера и запись заявки идут под одной блокировкой
    hotel = await get_hotel(db, hotel_id, lock=True)
    now = datetime.now(UTC)
    expires_at = deadline(data.check_in, hotel, now)
    query = available(data, now).where(Room.hotel_id == hotel.id)
    if data.room_id:
        query = query.where(Room.id == data.room_id)
    else:
        query = query.where(Room.room_type_id == data.room_type_id)
    room = await db.scalar(
        query.order_by(Room.price_per_night, Room.id).limit(1)
    )
    if not room:
        raise HTTPException(409, "Нет доступного номера")
    booking = Booking(
        room_id=room.id,
        user_id=user_id,
        check_in=data.check_in,
        check_out=data.check_out,
        guests_count=data.guests_count,
        price_per_night=room.price_per_night,
        expires_at=expires_at,
    )
    return await save(db, booking, "created")


async def locked_booking(
    db: AsyncSession, booking_id: int, user_id: int
) -> Booking:
    hotel_id = await db.scalar(
        select(Room.hotel_id)
        .join(Booking)
        .where(Booking.id == booking_id, Booking.user_id == user_id)
    )
    if not hotel_id:
        raise HTTPException(404, "Бронь не найдена")
    await get_hotel(db, hotel_id, lock=True)
    booking = await detail(
        db, bookings().with_for_update(of=Booking), booking_id
    )
    now = datetime.now(UTC)
    if (
        booking.status not in (Status.PENDING, Status.CONFIRMED)
        or booking.status == Status.PENDING
        and booking.expires_at <= now
        or arrival(booking.check_in, booking.room.hotel) <= now
    ):
        raise HTTPException(409, "Эту бронь уже нельзя изменить")
    return booking


async def edit(
    db: AsyncSession, booking: Booking, data: BookingPatch
) -> Booking:
    changes = {
        key: value
        for key, value in data.model_dump(exclude_unset=True).items()
        if getattr(booking, key) != value
    }
    if not changes:
        return booking
    check_in = changes.get("check_in", booking.check_in)
    check_out = changes.get("check_out", booking.check_out)
    if check_in >= check_out:
        raise HTTPException(422, "Выезд должен быть позже заезда")
    stay = Stay(
        check_in=check_in,
        check_out=check_out,
        guests_count=data.guests_count or booking.guests_count,
    )
    now = datetime.now(UTC)
    expires_at = deadline(check_in, booking.room.hotel, now)
    if booking.status == Status.PENDING:
        expires_at = min(expires_at, booking.expires_at)
    query = available(stay, now, exclude=booking.id).where(
        Room.id == booking.room_id
    )
    if not await db.scalar(query):
        raise HTTPException(409, "Номер недоступен")
    if "check_in" in changes or "check_out" in changes:
        booking.price_per_night = booking.room.price_per_night
    apply_changes(booking, changes)
    booking.status = Status.PENDING
    booking.expires_at = expires_at
    booking.decided_by = booking.decided_at = None
    return await save(db, booking, "updated")


async def cancel(db: AsyncSession, booking: Booking) -> None:
    booking.status = Status.CANCELLED
    await db.commit()
    await events.notify(booking.id, "cancelled")


def managed(user_id: int):
    return bookings().where(Hotel.deleted_at.is_(None), managed_by(user_id))


async def decide(
    db: AsyncSession, booking_id: int, user_id: int, status: Status
) -> Booking:
    hotel_id = await db.scalar(
        select(Room.hotel_id).join(Booking).where(Booking.id == booking_id)
    )
    if not hotel_id:
        raise HTTPException(404, "Бронь не найдена")
    await get_hotel(db, hotel_id, lock=True)
    booking = await detail(
        db, managed(user_id).with_for_update(of=Booking), booking_id
    )
    if booking.user_id == user_id:
        raise HTTPException(403, "Нельзя принять решение по своей брони")
    now = datetime.now(UTC)
    if booking.status != Status.PENDING or booking.expires_at <= now:
        raise HTTPException(409, "Бронь больше не ожидает решения")
    if status == Status.CONFIRMED and not booking.room.is_active:
        raise HTTPException(
            409, "Нельзя подтвердить бронь отключенного номера"
        )
    booking.status = status
    booking.decided_by = user_id
    booking.decided_at = now
    return await save(db, booking, status.value)
