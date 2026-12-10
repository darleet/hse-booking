import asyncio
import logging
from datetime import UTC, datetime
from time import monotonic

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import engine, session_factory
from app.models import Booking, BookingStatus
from app.services import events
from app.services.bookings import expire_due


async def expire(db: AsyncSession, booking_id: int | None = None) -> None:
    statement = expire_due(datetime.now(UTC))
    if booking_id is not None:
        statement = statement.where(Booking.id == booking_id)
    expired = (await db.scalars(statement.returning(Booking.id))).all()
    await db.commit()
    for item in expired:
        await events.notify(item, "expired")


async def restore_timers() -> None:
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(Booking.id, Booking.expires_at).where(
                    Booking.status == BookingStatus.PENDING
                )
            )
        ).all()
    for booking_id, expires_at in rows:
        await events.schedule(booking_id, expires_at)


async def listen() -> None:
    async with events.redis.pubsub() as channel:
        await channel.subscribe("__keyevent@0__:expired")
        await restore_timers()
        sweep = monotonic()
        while True:
            if monotonic() >= sweep:
                async with session_factory() as db:
                    await expire(db)
                sweep = monotonic() + 30
            message = await channel.get_message(
                ignore_subscribe_messages=True, timeout=1
            )
            if message and message["data"].startswith(events.PREFIX):
                value = message["data"].removeprefix(events.PREFIX)
                if (
                    value.isdecimal()
                    and len(value) <= 19
                    and int(value) < 2**63
                ):
                    async with session_factory() as db:
                        await expire(db, int(value))


async def main():
    if events.redis is None:
        raise RuntimeError("Укажите REDIS_URL")
    try:
        while True:
            try:
                await listen()
            except RedisError:
                logging.warning("Нет связи с Redis")
                async with session_factory() as db:
                    await expire(db)
                await asyncio.sleep(5)
    finally:
        await events.redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
