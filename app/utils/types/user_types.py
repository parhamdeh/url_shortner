
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class UserCreateInputType:
    """
    Data required to create a user after OTP verification.
    """

    email: str
    username: str
    last_name: str
    password: str
    birth_date: date | None = None
