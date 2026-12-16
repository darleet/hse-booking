from datetime import UTC, datetime, time

from fastapi import HTTPException
from sqlalchemy import Date, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, joinedload

from app.models import Booking, Hotel, Room, RoomType
from app.schemas.room import RoomFilters, Search, Stay
from app.services.hotels import active_booking, managed_hotel

CHECK_IN = time(14)


def rooms():
    return (
        select(Room)
        .join(Hotel)
        .where(Hotel.deleted_at.is_(None))
        .options(contains_eager(Room.hotel), joinedload(Room.room_type))
    )


def available(stay: Stay, now: datetime, exclude: int | None = None):
    busy = select(Booking.id).where(
        Booking.room_id == Room.id,
        Booking.check_in < stay.check_out,
        Booking.check_out > stay.check_in,
        active_booking(now),
    )
    if exclude is not None:
        busy = busy.where(Booking.id != exclude)
    local_start = datetime.combine(stay.check_in, CHECK_IN)
    return rooms().where(
        Room.is_active,
        Room.capacity >= stay.guests_count,
        func.timezone(Hotel.timezone, now) < local_start,
        ~busy.exists(),
    )


def filtered(params: RoomFilters):
    query = available(params, datetime.now(UTC))
    for column, value in [
        (Hotel.country, params.country),
        (Hotel.city, params.city),
        (Room.hotel_id, params.hotel_id),
        (Room.room_type_id, params.room_type_id),
    ]:
        if value is not None:
            query = query.where(column == value)
    price = Room.price_per_night
    if params.min_price:
        query = query.where(price >= params.min_price)
    if params.max_price:
        query = query.where(price <= params.max_price)
    return query


def search(params: Search):
    price = Room.price_per_night
    return filtered(params).order_by(
        price if params.sort == "price_asc" else price.desc(), Room.id
    )


async def hotel_for_room(db: AsyncSession, room_id: int) -> int:
    hotel_id = await db.scalar(select(Room.hotel_id).filter_by(id=room_id))
    if not hotel_id:
        raise HTTPException(404, "Номер не найден")
    return hotel_id


async def save(db: AsyncSession, room: Room) -> Room:
    if room.id:
        now = datetime.now(UTC)
        with db.no_autoflush:
            max_guests = await db.scalar(
                select(func.max(Booking.guests_count))
                .join(Room)
                .join(Hotel)
                .where(
                    Booking.room_id == room.id,
                    Booking.check_out
                    > func.timezone(Hotel.timezone, now).cast(Date),
                    active_booking(now),
                )
            )
        if max_guests is not None and not room.is_active:
            raise HTTPException(409, "У номера есть действующие бронирования")
        if max_guests is not None and max_guests > room.capacity:
            raise HTTPException(409, "Вместимость меньше числа гостей в брони")
    with db.no_autoflush:
        category = await db.get(RoomType, room.room_type_id)
    if not category:
        raise HTTPException(422, "Неизвестная категория")
    db.add(room)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(409, "Номер уже существует") from exc
    result = await db.scalar(
        rooms()
        .where(Room.id == room.id)
        .execution_options(populate_existing=True)
    )
    await db.commit()
    return result


async def for_edit(db: AsyncSession, room_id: int, user_id: int) -> Room:
    hotel_id = await hotel_for_room(db, room_id)
    await managed_hotel(db, hotel_id, user_id)
    return await db.get(Room, room_id)
