import json
import logging
import os
from datetime import datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError

PREFIX = "booking:expiration:"
url = os.getenv("REDIS_URL")
redis = (
    Redis.from_url(
        url, decode_responses=True, socket_connect_timeout=1, socket_timeout=2
    )
    if url
    else None
)
logger = logging.getLogger(__name__)


async def schedule(booking_id: int, expires_at: datetime) -> None:
    await redis.set(
        f"{PREFIX}{booking_id}",
        "1",
        pxat=int(expires_at.timestamp() * 1000) + 1,
    )


async def notify(
    booking_id: int, action: str, expires_at: datetime | None = None
) -> None:
    if redis is None:
        return
    try:
        if expires_at:
            await schedule(booking_id, expires_at)
        else:
            await redis.delete(f"{PREFIX}{booking_id}")
        await redis.publish(
            f"booking.{action}", json.dumps({"booking_id": booking_id})
        )
    except RedisError:
        logger.warning("Не удалось отправить событие брони %s", booking_id)
