from typing import Annotated

from pydantic import Field, SecretStr

from app.schemas.common import Input, Name, Output

Password = Annotated[SecretStr, Field(min_length=8, max_length=128)]


class Login(Input):
    login: Name
    password: Password


class Register(Login):
    first_name: Name
    last_name: Name


class Profile(Output):
    id: int
    login: str
    first_name: str
    last_name: str


class Tokens(Output):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class Refresh(Input):
    refresh_token: SecretStr = Field(min_length=1, max_length=256)


class ChangePassword(Input):
    current_password: Password
    new_password: Password
