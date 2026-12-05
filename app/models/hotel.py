from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Entity

if TYPE_CHECKING:
    from app.models import HotelManager, Room, User


class Hotel(Entity):
    __tablename__ = "hotels"

    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    deleted_at: Mapped[datetime | None]
    owner: Mapped[User] = relationship()
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str]
    country: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str] = mapped_column(String(255))
    timezone: Mapped[str] = mapped_column(String(64))

    rooms: Mapped[list[Room]] = relationship(back_populates="hotel")
    managers: Mapped[list[HotelManager]] = relationship(back_populates="hotel")
