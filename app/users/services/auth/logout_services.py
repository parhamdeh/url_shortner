
"""Authentication services for user logout."""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from app.users.exceptions.auth_exceptions import InvalidCredentialsError

if TYPE_CHECKING:
    from app.users.models import User


def logout_user(*, user: User, refresh_token: str) -> None:
    """
    Blacklist a user's refresh token.

    Args:
        user: Currently authenticated user.
        refresh_token: Refresh token to invalidate.

    Raises:
        InvalidCredentialsError: If the token is invalid or belongs
            to another user.
    """
    try:
        token = RefreshToken(refresh_token)

        token_user_id = token.get("user_id")

        if token_user_id is None or str(token_user_id) != str(user.pk):
            raise InvalidCredentialsError(
                message="Invalid refresh token."
            )

        token.blacklist()

    except TokenError as exc:
        raise InvalidCredentialsError(
            message="Invalid refresh token."
        ) from exc
