"""Загрузка примеров в локальную базу через python -m app.demo"""

import asyncio
import os

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import engine, session_factory
from app.models import Hotel, HotelManager, Room, RoomType, User
from app.services.auth import passwords


async def seed(db: AsyncSession, password: str) -> None:
    if not 8 <= len(password) <= 128:
        raise ValueError("Укажите DEMO_PASSWORD длиной от 8 до 128 символов")
    users = {}
    for login, name in [
        ("demo-owner", "Олег"),
        ("demo-manager", "Анна"),
        ("demo-guest", "Иван"),
    ]:
        user = await db.scalar(select(User).filter_by(login=login))
        if not user:
            user = User(
                login=login,
                first_name=name,
                last_name="Миронов",
                password_hash=await asyncio.to_thread(
                    passwords.hash, password
                ),
            )
            db.add(user)
        elif not await asyncio.to_thread(
            passwords.verify, password, user.password_hash
        ):
            raise ValueError(f"Логин {login} уже занят")
        users[login] = user

    types = {t.code: t.id for t in await db.scalars(select(RoomType))}
    for name, city, rate in [
        ("Маяк", "Казань", 3200),
        ("Лесной", "Москва", 4500),
    ]:
        owner = users["demo-owner"]
        if await db.scalar(
            select(Hotel.id).filter_by(owner_id=owner.id, name=name)
        ):
            continue
        hotel = Hotel(
            name=name,
            owner=owner,
            city=city,
            country="Россия",
            address="Парковая, 1",
            description="Рядом с парком",
            timezone="Europe/Moscow",
        )
        hotel.managers.append(HotelManager(user=users["demo-manager"]))
        for number, code, capacity, price in [
            ("101", "double", 2, rate),
            ("102", "double", 2, rate + 500),
            ("103", "family", 4, rate + 2000),
        ]:
            hotel.rooms.append(
                Room(
                    number=number,
                    room_type_id=types[code],
                    floor=1,
                    capacity=capacity,
                    description="Вид на парк",
                    price_per_night=price,
                )
            )
        db.add(hotel)
    await db.commit()


async def main():
    try:
        async with session_factory() as db:
            await seed(db, os.getenv("DEMO_PASSWORD", ""))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
