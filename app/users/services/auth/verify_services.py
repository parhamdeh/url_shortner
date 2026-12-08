
"""Services for authentication verification."""

from __future__ import annotations

import hashlib
import hmac

from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils.translation import gettext_lazy as _

from django_redis import get_redis_connection
from redis.exceptions import LockError, RedisError

from rest_framework_simplejwt.tokens import RefreshToken

from app.utils.exceptions.app import ApplicationError
from app.users.exceptions.otp_exceptions import (
    InvalidOTPError,
    OTPAttemptsExceededError,
    PendingRegistrationNotFoundError,
)
from app.users.exceptions.auth_exceptions import (
    EmailAlreadyExistsError,
    UsernameAlreadyExistsError,
)

from app.utils.types.auth_types import (
    AuthVerifyRegistrationOTPInputType,
    AuthTokenResultType,
)


User = get_user_model()

REGISTRATION_KEY_PREFIX = "users:registration:"
REGISTRATION_LOCK_PREFIX = "users:registration:lock:"

OTP_MAX_ATTEMPTS = 5
OTP_LOCK_TIMEOUT = 30
OTP_LOCK_BLOCKING_TIMEOUT = 5


def _build_registration_key(email: str) -> str:
    """
    Build the Redis key for a pending registration.

    Args:
        email: User email address.

    Returns:
        Hashed Redis registration key.
    """

    normalized_email = email.strip().lower()
    email_hash = hashlib.sha256(
        normalized_email.encode("utf-8")
    ).hexdigest()

    return f"{REGISTRATION_KEY_PREFIX}{email_hash}"


def _hash_otp(email: str, otp: str) -> str:
    """
    Create an HMAC digest for OTP verification.

    Args:
        email: Registration email.
        otp: Submitted OTP.

    Returns:
        HMAC-SHA256 hexadecimal digest.
    """

    normalized_email = email.strip().lower()

    message = f"{normalized_email}:{otp}".encode("utf-8")
    secret = settings.SECRET_KEY.encode("utf-8")

    return hmac.new(
        secret,
        message,
        hashlib.sha256,
    ).hexdigest()


def _get_pending_registration(
    registration_key: str,
) -> dict[str, Any]:
    """
    Retrieve pending registration data from Redis.

    Args:
        registration_key: Redis registration key.

    Returns:
        Pending registration data.

    Raises:
        PendingRegistrationNotFoundError: If registration does not exist.
    """

    registration_data = cache.get(registration_key)

    if not isinstance(registration_data, dict):
        raise PendingRegistrationNotFoundError(
            str(_("Pending registration was not found or has expired."))
        )

    return registration_data


def _validate_otp(
    *,
    email: str,
    submitted_otp: str,
    registration_key: str,
    registration_data: dict[str, Any],
) -> None:
    """
    Validate OTP and update failed-attempt counter.

    Args:
        email: Registration email.
        submitted_otp: OTP provided by the user.
        registration_key: Redis registration key.
        registration_data: Stored registration information.

    Raises:
        InvalidOTPError: If OTP is incorrect.
        OTPAttemptsExceededError: If maximum attempts are exceeded.
        ApplicationError: If registration TTL cannot be determined.
    """

    attempts = int(registration_data.get("attempts", 0))

    if attempts >= OTP_MAX_ATTEMPTS:
        cache.delete(registration_key)
        raise OTPAttemptsExceededError(
            str(_("Maximum OTP verification attempts exceeded."))
        )

    stored_hash = registration_data.get("otp_hash")

    if not isinstance(stored_hash, str):
        raise ApplicationError(
            str(_("Invalid pending registration data."))
        )

    submitted_hash = _hash_otp(email, submitted_otp)

    if not hmac.compare_digest(stored_hash, submitted_hash):
        attempts += 1
        registration_data["attempts"] = attempts

        remaining_ttl = cache.ttl(registration_key)

        if remaining_ttl is None or remaining_ttl <= 0:
            cache.delete(registration_key)
            raise PendingRegistrationNotFoundError(
                str(_("Pending registration has expired."))
            )

        cache.set(
            registration_key,
            registration_data,
            timeout=remaining_ttl,
        )

        if attempts >= OTP_MAX_ATTEMPTS:
            cache.delete(registration_key)
            raise OTPAttemptsExceededError(
                str(_("Maximum OTP verification attempts exceeded."))
            )

        raise InvalidOTPError(
            str(_("The submitted OTP is invalid."))
        )


def _create_user(
    registration_data: dict[str, Any],
) -> Any:
    """
    Create a user using validated pending registration data.

    The password is already hashed before being stored in Redis.

    Args:
        registration_data: Validated pending registration data.

    Returns:
        Newly created user instance.

    Raises:
        EmailAlreadyExistsError: If email is already registered.
        UsernameAlreadyExistsError: If username is already registered.
    """

    email = str(registration_data["email"]).strip().lower()
    username = str(registration_data["username"]).strip()

    if User.objects.filter(email=email).exists():
        raise EmailAlreadyExistsError(
            str(_("This email address is already registered."))
        )

    if User.objects.filter(username=username).exists():
        raise UsernameAlreadyExistsError(
            str(_("This username is already taken."))
        )

    try:
        return User.objects.create(
            email=email,
            username=username,
            last_name=registration_data["last_name"],
            password=registration_data["password"],
            birth_date=registration_data.get("birth_date"),
        )
    except IntegrityError as exc:
        raise ApplicationError(
            str(_("Could not create the user account."))
        ) from exc


def _generate_auth_tokens(user: Any) -> tuple[str, str]:
    """
    Generate SimpleJWT access and refresh tokens.

    Args:
        user: Authenticated user instance.

    Returns:
        Tuple containing access token and refresh token.
    """

    refresh = RefreshToken.for_user(user)

    return (
        str(refresh.access_token),
        str(refresh),
    )


def verify_registration_otp(
    data: AuthVerifyRegistrationOTPInputType,
) -> AuthTokenResultType:
    """
    Verify registration OTP, create the user and issue JWT tokens.

    A Redis lock prevents concurrent verification of the same
    pending registration.

    Args:
        data: Registration verification input.

    Returns:
        Authentication result containing user and JWT tokens.

    Raises:
        PendingRegistrationNotFoundError: Registration is missing or expired.
        InvalidOTPError: Submitted OTP is incorrect.
        OTPAttemptsExceededError: Maximum failed attempts reached.
        ApplicationError: Redis or registration processing failure.
    """

    email = data.email.strip().lower()

    registration_key = _build_registration_key(email)
    lock_key = f"{REGISTRATION_LOCK_PREFIX}{registration_key}"

    redis_connection = get_redis_connection("default")

    lock = redis_connection.lock(
        lock_key,
        timeout=OTP_LOCK_TIMEOUT,
        blocking_timeout=OTP_LOCK_BLOCKING_TIMEOUT,
    )

    try:
        acquired = lock.acquire(blocking=True)

        if not acquired:
            raise ApplicationError(
                str(_("Registration verification is already in progress."))
            )

        try:
            registration_data = _get_pending_registration(
                registration_key
            )

            stored_email = str(
                registration_data.get("email", "")
            ).strip().lower()

            if not hmac.compare_digest(stored_email, email):
                raise PendingRegistrationNotFoundError(
                    str(_("Pending registration was not found."))
                )

            _validate_otp(
                email=email,
                submitted_otp=data.otp,
                registration_key=registration_key,
                registration_data=registration_data,
            )

            with transaction.atomic():
                user = _create_user(registration_data)

            access_token, refresh_token = _generate_auth_tokens(user)

            cache.delete(registration_key)

            return AuthTokenResultType(
                user=user,
                access_token=access_token,
                refresh_token=refresh_token,
            )

        finally:
            lock.release()

    except (ApplicationError, LockError):
        raise

    except RedisError as exc:
        raise ApplicationError(
            str(_("Authentication storage is temporarily unavailable."))
        ) from exc
