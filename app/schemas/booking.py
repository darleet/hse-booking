from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import computed_field, model_validator

from app.models import BookingStatus
from app.schemas.common import Id, Input, Output, Pagination, Patch
from app.schemas.room import Count, RoomInfo, Stay


class BookingCreate(Stay):
    room_id: Id | None = None
    hotel_id: Id | None = None
    room_type_id: Id | None = None

    @model_validator(mode="after")
    def check_target(self):
        if self.room_id:
            if self.hotel_id or self.room_type_id:
                raise ValueError("Для конкретного номера достаточно room_id")
        elif not (self.hotel_id and self.room_type_id):
            raise ValueError("Укажите номер или отель и категорию")
        return self


class BookingFilter(Pagination):
    status: BookingStatus | None = None
    hotel_id: Id | None = None
    check_in: date | None = None
    check_out: date | None = None

    @model_validator(mode="after")
    def check_dates(self):
        if (
            self.check_in
            and self.check_out
            and self.check_in >= self.check_out
        ):
            raise ValueError("Неверный период")
        return self


class BookingInfo(Output):
    id: int
    user_id: int
    room: RoomInfo
    guests_count: int
    check_in: date
    check_out: date
    price_per_night: Decimal
    status: BookingStatus
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
    decided_at: datetime | None
    decided_by: int | None

    @model_validator(mode="after")
    def effective_status(self):
        if (
            self.status == BookingStatus.PENDING
            and self.expires_at <= datetime.now(UTC)
        ):
            self.status = BookingStatus.EXPIRED
        return self

    @computed_field
    @property
    def total_price(self) -> Decimal:
        return self.price_per_night * (self.check_out - self.check_in).days


class BookingPatch(Patch):
    check_in: date | None = None
    check_out: date | None = None
    guests_count: Count | None = None


class Decision(Input):
    status: Literal[BookingStatus.CONFIRMED, BookingStatus.REJECTED]
