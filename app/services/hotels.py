from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Booking, BookingStatus, Hotel, HotelManager, Room, User


def managed_by(user_id: int):
    return or_(
        Hotel.owner_id == user_id,
        Hotel.managers.any(HotelManager.user_id == user_id),
    )


def active_booking(now):
    return or_(
        Booking.status == BookingStatus.CONFIRMED,
        and_(
            Booking.status == BookingStatus.PENDING, Booking.expires_at > now
        ),
    )


async def get_hotel(db: AsyncSession, hotel_id: int, *, lock=False) -> Hotel:
    query = select(Hotel).filter_by(id=hotel_id, deleted_at=None)
    hotel = await db.scalar(query.with_for_update() if lock else query)
    if not hotel:
        raise HTTPException(404, "Отель не найден")
    return hotel


async def managed_hotel(
    db: AsyncSession,
    hotel_id: int,
    user_id: int,
    *,
    owner_only=False,
    lock=True,
) -> Hotel:
    hotel = await get_hotel(db, hotel_id, lock=lock)
    if hotel.owner_id != user_id:
        if owner_only or not await db.get(HotelManager, (user_id, hotel_id)):
            raise HTTPException(403, "Нет прав на управление отелем")
    return hotel


async def delete_hotel(db: AsyncSession, hotel: Hotel) -> None:
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(hotel.timezone)).date()
    if await db.scalar(
        select(Booking.id)
        .join(Room)
        .where(
            Room.hotel_id == hotel.id,
            Booking.check_out > today,
            active_booking(now),
        )
        .limit(1)
    ):
        raise HTTPException(409, "В отеле есть активные бронирования")
    hotel.deleted_at = now
    await db.commit()


async def assign(db: AsyncSession, hotel: Hotel, login: str) -> User:
    user = await db.scalar(select(User).filter_by(login=login))
    if not user:
        raise HTTPException(404, "Пользователь не найден")
    if user.id == hotel.owner_id or await db.get(
        HotelManager, (user.id, hotel.id)
    ):
        raise HTTPException(409, "Пользователь уже управляет отелем")
    db.add(HotelManager(user_id=user.id, hotel_id=hotel.id))
    await db.commit()
    return user
