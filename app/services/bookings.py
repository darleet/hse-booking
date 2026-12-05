from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import case, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from app.models import Booking, Hotel, Room
from app.models import BookingStatus as Status
from app.schemas.booking import BookingCreate, BookingFilter
from app.services.hotels import get_hotel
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


async def save(db: AsyncSession, booking: Booking) -> Booking:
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
    await db.execute(expire_due(now).where(Booking.room_id == room.id))
    booking = Booking(
        room_id=room.id,
        user_id=user_id,
        check_in=data.check_in,
        check_out=data.check_out,
        guests_count=data.guests_count,
        price_per_night=room.price_per_night,
        expires_at=expires_at,
    )
    return await save(db, booking)
