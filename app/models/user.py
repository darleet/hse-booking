from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import CreatedAt, Entity

if TYPE_CHECKING:
    from app.models import Booking, HotelManager, RoomView, UserSession


class User(Entity):
    __tablename__ = "users"

    login: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str]
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[CreatedAt]

    sessions: Mapped[list[UserSession]] = relationship(back_populates="user")
    assignments: Mapped[list[HotelManager]] = relationship(
        back_populates="user"
    )
    views: Mapped[list[RoomView]] = relationship(back_populates="user")
    bookings: Mapped[list[Booking]] = relationship(
        foreign_keys="Booking.user_id", back_populates="user"
    )
    decisions: Mapped[list[Booking]] = relationship(
        foreign_keys="Booking.decided_by", back_populates="manager"
    )
