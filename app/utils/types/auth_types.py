from dataclasses import dataclass

from app.utils.types.user_types import UserCreateInputType


@dataclass
class AuthRegisterTypes(UserCreateInputType):
    pass


@dataclass
class AuthLoginTypes:
    username: str
    password: str

