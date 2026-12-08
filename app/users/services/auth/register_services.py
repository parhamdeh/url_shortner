
"""Registration services for user authentication."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.cache import cache

from app.sms_gateway.task import deliver_message
from app.utils.types.auth_types import AuthRegisterTypes
from app.utils.exceptions import ApplicationError
from app.users.exceptions.otp_exceptions import PendingRegistrationAlreadyExistsError

logger = logging.getLogger(__name__)

OTP_LENGTH = 6
OTP_TTL = 300
REGISTRATION_TTL = 300

REGISTRATION_KEY_PREFIX = "users:registration:"
OTP_DELIVERY_KEY_PREFIX = "users:otp:delivery:"


def _generate_otp() -> str:
    """
    Generate a cryptographically secure numeric OTP.

    Returns:
        A six-digit OTP code.
    """

    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def _build_registration_key(email: str) -> str:
    """
    Build a privacy-preserving Redis key for registration data.

    Args:
        email: User email address.

    Returns:
        A hashed registration cache key.
    """

    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()

    return f"{REGISTRATION_KEY_PREFIX}{digest}"


def _hash_otp(*, email: str, otp: str) -> str:
    """
    Create an HMAC digest of an OTP.

    Args:
        email: Registration email address.
        otp: Plaintext OTP.

    Returns:
        HMAC-SHA256 digest.
    """

    message = f"{email}:{otp}".encode("utf-8")

    return hmac.new(
        key=settings.SECRET_KEY.encode("utf-8"),
        msg=message,
        digestmod=hashlib.sha256,
    ).hexdigest()


def _prepare_registration_data(
    data: AuthRegisterTypes,
    *,
    otp: str,
) -> dict[str, Any]:
    """
    Prepare registration data for temporary cache storage.

    Password and OTP are never stored in plaintext here.

    Args:
        data: Validated registration input.
        otp: Generated plaintext OTP.

    Returns:
        Serializable registration data.
    """

    email = data.email.strip().lower()

    return {
        "email": email,
        "username": data.username.strip(),
        "last_name": data.last_name.strip(),
        "password": make_password(data.password),
        "birth_date": (
            data.birth_date.isoformat()
            if data.birth_date is not None
            else None
        ),
        "otp_hash": _hash_otp(
            email=email,
            otp=otp,
        ),
        "attempts": 0,
    }


def _queue_registration_otp(
    *,
    email: str,
    delivery_key: str,
    registration_id: str,
) -> None:
    """
    Queue registration OTP delivery through Celery.

    The plaintext OTP is retrieved by the Celery task from cache.

    Args:
        email: Registration recipient.
        delivery_key: Cache key containing the plaintext OTP.
        registration_id: Unique registration identifier.
    """

    deliver_message.delay(
        channel="email",
        recipient=email,
        template="registration_otp",
        context={
            "delivery_key": delivery_key,
        },
        idempotency_key=f"registration:{registration_id}",
    )


def register_user(data: AuthRegisterTypes) -> dict[str, Any]:
    """
    Initiate user registration and OTP verification.

    The user is not created in the database at this stage.

    Steps:
        1. Generate a secure OTP.
        2. Hash the password and OTP.
        3. Store pending registration data in cache.
        4. Store temporary OTP delivery payload in cache.
        5. Queue asynchronous message delivery.

    Args:
        data: Validated registration information.

    Returns:
        Registration status and expiration information.

    Raises:
        PendingRegistrationAlreadyExistsError:
            An active registration already exists.
        ApplicationError:
            Cache storage or message queueing fails.
    """

    email = data.email.strip().lower()

    otp = _generate_otp()

    registration_id = secrets.token_urlsafe(32)

    registration_key = _build_registration_key(email)

    delivery_key = f"{OTP_DELIVERY_KEY_PREFIX}{registration_id}"

    registration_data = _prepare_registration_data(
        data,
        otp=otp,
    )

    registration_saved = False
    delivery_saved = False

    try:
        # Store the temporary OTP delivery payload.
        cache.set(
        delivery_key,
        otp,
        timeout=OTP_TTL,
        )
        delivery_saved = True

        if not delivery_saved:
            raise ApplicationError(
                message="Could not store OTP delivery payload."
            )

        # Atomically prevent duplicate active registrations.
        registration_saved = cache.add(
            registration_key,
            registration_data,
            timeout=REGISTRATION_TTL,
        )

        if not registration_saved:
            raise PendingRegistrationAlreadyExistsError(
                message="An active registration already exists.",
                extra={"field": "email"},
            )

        # Queue asynchronous OTP delivery.
        _queue_registration_otp(
            email=email,
            delivery_key=delivery_key,
            registration_id=registration_id,
        )

    except PendingRegistrationAlreadyExistsError:
        if delivery_saved:
            cache.delete(delivery_key)

        raise

    except Exception as exc:
        # Remove temporary data if registration initialization fails.
        if registration_saved:
            cache.delete(registration_key)

        if delivery_saved:
            cache.delete(delivery_key)

        logger.exception(
            "Registration initialization failed."
        )

        raise ApplicationError(
            message="Could not initiate user registration."
        ) from exc

    return {
        "email": email,
        "message": "Verification code has been queued for delivery.",
        "expires_in": REGISTRATION_TTL,
    }
