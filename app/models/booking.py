from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import CreatedAt, Entity

if TYPE_CHECKING:
    from app.models import Room, User


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class Booking(Entity):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("guests_count > 0", name="ck_bookings_guests_count"),
        CheckConstraint("check_in < check_out", name="ck_bookings_dates"),
        CheckConstraint("created_at < expires_at", name="ck_bookings_expiry"),
        CheckConstraint(
            "price_per_night > 0 AND price_per_night <> 'NaN'",
            name="ck_bookings_price",
        ),
        CheckConstraint(
            "(decided_by IS NULL) = (decided_at IS NULL)",
            name="ck_bookings_decision_pair",
        ),
        # При отмене подтвержденной брони сохраняем решение управляющего
        CheckConstraint(
            "status = 'cancelled' OR "
            "(status IN ('confirmed', 'rejected')) = (decided_by IS NOT NULL)",
            name="ck_bookings_decision_status",
        ),
        # День выезда доступен для следующего заселения
        ExcludeConstraint(
            ("room_id", "="),
            (text("daterange(check_in, check_out, '[)')"), "&&"),
            where=text("status IN ('pending', 'confirmed')"),
            name="ex_bookings_room_dates",
        ),
        Index(None, "user_id", "created_at"),
        Index(
            "ix_bookings_pending",
            "expires_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), index=True)
    guests_count: Mapped[int] = mapped_column(SmallInteger, default=1)
    check_in: Mapped[date]
    check_out: Mapped[date]
    price_per_night: Mapped[Decimal]
    status: Mapped[BookingStatus] = mapped_column(
        Enum(
            BookingStatus,
            name="ck_bookings_status",
            length=20,
            native_enum=False,
            create_constraint=True,
            values_callable=lambda members: [item.value for item in members],
        ),
        server_default=BookingStatus.PENDING.value,
    )
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )
    expires_at: Mapped[datetime]
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]

    room: Mapped[Room] = relationship(back_populates="bookings")
    user: Mapped[User] = relationship(
        foreign_keys=[user_id], back_populates="bookings"
    )
    manager: Mapped[User | None] = relationship(
        foreign_keys=[decided_by], back_populates="decisions"
    )
