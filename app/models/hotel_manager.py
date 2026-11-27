from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models import Hotel, User


class HotelManager(Base):
    __tablename__ = "hotel_managers"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    hotel_id: Mapped[int] = mapped_column(
        ForeignKey("hotels.id"), primary_key=True, index=True
    )

    user: Mapped[User] = relationship(back_populates="assignments")
    hotel: Mapped[Hotel] = relationship(back_populates="managers")
