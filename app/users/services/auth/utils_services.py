
"""Shared utilities for registration authentication."""

import hashlib
import hmac
from typing import Any

from django.conf import settings

from rest_framework_simplejwt.tokens import RefreshToken


REGISTRATION_KEY_PREFIX = "users:registration:"


def normalize_email(email: str) -> str:
    """Normalize an email address consistently."""
    return email.strip().lower()


def build_registration_key(email: str) -> str:
    """Build a privacy-preserving registration cache key."""
    normalized_email = normalize_email(email)

    email_hash = hashlib.sha256(
        normalized_email.encode("utf-8")
    ).hexdigest()

    return f"{REGISTRATION_KEY_PREFIX}{email_hash}"


def hash_otp(*, email: str, otp: str) -> str:
    """Generate an HMAC-SHA256 digest for an OTP."""
    normalized_email = normalize_email(email)
    message = f"{normalized_email}:{otp}".encode("utf-8")

    return hmac.new(
        key=settings.SECRET_KEY.encode("utf-8"),
        msg=message,
        digestmod=hashlib.sha256,
    ).hexdigest()


def _generate_auth_tokens(user: Any) -> tuple[str, str]:
    """
    Generate SimpleJWT access and refresh tokens.

    Args:
        user: Newly authenticated user.

    Returns:
        Access and refresh JWT tokens.
    """
    refresh = RefreshToken.for_user(user)

    return (
        str(refresh.access_token),
        str(refresh),
    )