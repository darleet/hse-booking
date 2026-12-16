from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints, model_validator

from app.schemas.common import (
    Id,
    Input,
    Name,
    Output,
    Pagination,
    Patch,
    reject_bool,
)
from app.schemas.hotel import HotelInfo

Number = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)
]
Floor = Annotated[
    int, Field(ge=-32768, le=32767), BeforeValidator(reject_bool)
]
Count = Annotated[int, Field(ge=1, le=32767), BeforeValidator(reject_bool)]
Price = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class RoomCreate(Input):
    number: Number
    room_type_id: Id
    floor: Floor
    capacity: Count
    description: str
    price_per_night: Price


class RoomPatch(Patch):
    number: Number | None = None
    room_type_id: Id | None = None
    floor: Floor | None = None
    capacity: Count | None = None
    description: str | None = None
    price_per_night: Price | None = None
    is_active: bool | None = None


class TypeInfo(Output):
    id: int
    code: str
    name: str
    description: str


class RoomInfo(Output):
    id: int
    number: str
    floor: int
    capacity: int
    description: str
    price_per_night: Decimal
    is_active: bool
    room_type: TypeInfo
    hotel: HotelInfo


class Stay(Input):
    check_in: date
    check_out: date
    guests_count: Count

    @model_validator(mode="after")
    def check_dates(self):
        if self.check_out <= self.check_in:
            raise ValueError("Выезд должен быть позже заезда")
        return self


class RoomFilters(Stay, Pagination):
    guests_count: Count = 1
    country: Name | None = None
    city: Name | None = None
    hotel_id: Id | None = None
    room_type_id: Id | None = None
    min_price: Price | None = None
    max_price: Price | None = None

    @model_validator(mode="after")
    def check_prices(self):
        if (
            self.min_price
            and self.max_price
            and self.min_price > self.max_price
        ):
            raise ValueError("Неверный диапазон цен")
        return self


class Search(RoomFilters):
    sort: Literal["price_asc", "price_desc"] = "price_asc"
