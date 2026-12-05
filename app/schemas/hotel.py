from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, StringConstraints, field_validator

from app.schemas.common import Input, Name, Output, Patch

Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Address = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


class HotelCreate(Input):
    name: Title
    description: str
    country: Name
    city: Name
    address: Address
    timezone: str = Field(max_length=64)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ValueError("Неизвестный часовой пояс") from exc
        return value


class HotelPatch(Patch):
    name: Title | None = None
    description: str | None = None
    country: Name | None = None
    city: Name | None = None
    address: Address | None = None


class HotelInfo(Output):
    id: int
    name: str
    description: str
    country: str
    city: str
    address: str
    timezone: str


class ManagedHotel(HotelInfo):
    is_owner: bool


class ManagerCreate(Input):
    login: Name
