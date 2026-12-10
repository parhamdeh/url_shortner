
"""Authentication services for user login."""

from __future__ import annotations

from django.contrib.auth import authenticate
from django.utils.translation import gettext as _

from app.users.exceptions.auth_exceptions import InvalidCredentialsError
from app.users.services.auth.utils_services import _generate_auth_tokens, normalize_email
from app.utils.types.auth_types import (
    AuthLoginTypes,
    AuthTokenResultType,
)


def login_user(*, data: AuthLoginTypes) -> AuthTokenResultType:
    """
    Authenticate a user using email and password.

    Args:
        data: User login credentials.

    Returns:
        AuthTokenResultType: Authenticated user and JWT tokens.

    Raises:
        InvalidCredentialsError: If the credentials are invalid.
    """
    email = normalize_email(email=data.email)

    user = authenticate(
        email=email,
        password=data.password,
    )

    if user is None:
        raise InvalidCredentialsError(
            message=str(_("Invalid email or password."))
        )

    access_token, refresh_token = _generate_auth_tokens(user)

    return AuthTokenResultType(
        user=user,
        access_token=access_token,
        refresh_token=refresh_token,
    )
