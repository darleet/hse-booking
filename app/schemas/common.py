from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


def reject_bool(value: object) -> object:
    if isinstance(value, bool):
        raise ValueError("Ожидается целое число")
    return value


Id = Annotated[int, Field(gt=0, le=2**63 - 1), BeforeValidator(reject_bool)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Текст содержит нулевой байт")
        return value


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Patch(Input):
    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or any(
            getattr(self, name) is None for name in self.model_fields_set
        ):
            raise ValueError("Укажите изменяемые поля без null")
        return self


class Pagination(Input):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2**31 - 1)


class Page[T](Output):
    items: list[T]
    total: int
    limit: int
    offset: int
