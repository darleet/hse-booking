from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity

if TYPE_CHECKING:
    from app.models import Booking, Hotel, RoomType, RoomView


class Room(Entity):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("hotel_id", "number"),
        CheckConstraint("capacity > 0", name="ck_rooms_capacity"),
        CheckConstraint(
            "price_per_night > 0 AND price_per_night <> 'NaN'",
            name="ck_rooms_price",
        ),
        Index(
            "ix_rooms_available",
            "hotel_id",
            "room_type_id",
            "price_per_night",
            postgresql_where=text("is_active"),
        ),
    )

    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id"))
    room_type_id: Mapped[int] = mapped_column(
        ForeignKey("room_types.id"), index=True
    )
    number: Mapped[str] = mapped_column(String(20))
    floor: Mapped[int] = mapped_column(SmallInteger)
    description: Mapped[str]
    capacity: Mapped[int] = mapped_column(SmallInteger)
    price_per_night: Mapped[Decimal]
    is_active: Mapped[bool] = mapped_column(server_default=true())

    hotel: Mapped[Hotel] = relationship(back_populates="rooms")
    room_type: Mapped[RoomType] = relationship(back_populates="rooms")
    bookings: Mapped[list[Booking]] = relationship(back_populates="room")
    views: Mapped[list[RoomView]] = relationship(back_populates="room")
