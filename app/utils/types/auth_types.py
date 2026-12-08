from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.utils.types.user_types import UserCreateInputType


@dataclass(frozen=True)
class AuthRegisterTypes(UserCreateInputType):
    pass


@dataclass
class AuthLoginTypes:
    username: str
    password: str

@dataclass(frozen=True, slots=True)
class AuthVerifyRegistrationOTPInputType:
    """
    Input data required to verify a registration OTP.

    Attributes:
        email: Email address used during registration.
        otp: Six-digit verification code.
    """

    email: str
    otp: str


if TYPE_CHECKING:
    from app.users.models import User


@dataclass(frozen=True, slots=True)
class AuthTokenResultType:
    """Represent a successfully authenticated user and JWT tokens."""

    user: "User"
    access_token: str
    refresh_token: str