from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import CreatedAt, Entity

if TYPE_CHECKING:
    from app.models import Room, User


class RoomView(Entity):
    __tablename__ = "room_views"
    __table_args__ = (
        Index(None, "user_id", "viewed_at"),
        Index(None, "room_id", "viewed_at"),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    viewed_at: Mapped[CreatedAt]

    user: Mapped[User] = relationship(back_populates="views")
    room: Mapped[Room] = relationship(back_populates="views")
