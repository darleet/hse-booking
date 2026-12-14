from sqlalchemy import Numeric, case, cast, func, select

from app.models import Hotel, Room, RoomView
from app.schemas.room import RoomFilters
from app.services.rooms import filtered


def _ratio(left, right):
    return cast(func.least(left, right), Numeric) / func.greatest(left, right)


def ranked_rooms(params: RoomFilters, user_id: int):
    # Повторные просмотры усиливают влияние номера на среднюю оценку
    recent = (
        select(
            RoomView.room_id,
            Hotel.city,
            Room.room_type_id,
            Room.price_per_night,
            Room.capacity,
        )
        .select_from(RoomView)
        .join(RoomView.room)
        .join(Room.hotel)
        .where(RoomView.user_id == user_id)
        .order_by(RoomView.viewed_at.desc(), RoomView.id.desc())
        .limit(20)
        .cte("recent")
    )
    similarity = (
        case((Hotel.city == recent.c.city, 35), else_=0)
        + case((Room.room_type_id == recent.c.room_type_id, 30), else_=0)
        + 25 * _ratio(Room.price_per_night, recent.c.price_per_night)
        + 10 * _ratio(Room.capacity, recent.c.capacity)
    )
    score = (
        select(func.avg(similarity)).correlate(Room, Hotel).scalar_subquery()
    )
    return (
        filtered(params)
        .where(Room.id.not_in(select(recent.c.room_id)))
        .order_by(score.desc(), Room.price_per_night, Room.id)
    )
