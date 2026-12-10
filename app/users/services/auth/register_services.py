
"""Registration services for user authentication."""

from __future__ import annotations

import logging
import secrets
from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.cache import cache

from app.sms_gateway.task import deliver_message
from app.utils.types.auth_types import AuthRegisterTypes
from app.utils.exceptions.app import ApplicationError
from app.users.exceptions.otp_exceptions import (
    PendingRegistrationAlreadyExistsError,
)
from app.users.services.auth.utils_services import (
    build_registration_key,
    hash_otp,
    normalize_email,
)


logger = logging.getLogger(__name__)

OTP_LENGTH = 6
OTP_TTL = 300
REGISTRATION_TTL = 300

OTP_DELIVERY_KEY_PREFIX = "users:otp:delivery:"


def _generate_otp() -> str:
    """
    Generate a cryptographically secure numeric OTP.

    Returns:
        A six-digit OTP code.
    """
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


def _prepare_registration_data(
    data: AuthRegisterTypes,
    *,
    otp: str,
) -> dict[str, Any]:
    """
    Prepare registration data for temporary cache storage.

    The password and OTP are never stored in plaintext in the
    pending registration record.

    Args:
        data: Validated registration input.
        otp: Generated plaintext OTP.

    Returns:
        Serializable registration data.
    """
    email = normalize_email(data.email)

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
        "otp_hash": hash_otp(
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
    email = normalize_email(data.email)
    otp = _generate_otp()

    registration_id = secrets.token_urlsafe(32)

    registration_key = build_registration_key(email)
    print(registration_key, "**************************************")
    delivery_key = f"{OTP_DELIVERY_KEY_PREFIX}{registration_id}"

    registration_data = _prepare_registration_data(
        data,
        otp=otp,
    )

    registration_saved = False
    delivery_saved = False

    try:
        delivery_saved = cache.set(
            delivery_key,
            otp,
            timeout=OTP_TTL,
        )

        if not delivery_saved:
            raise ApplicationError(
                message="Could not store OTP delivery payload."
            )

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

        logger.info(
            "Registration initialized: key_fingerprint=%s",
            __import__("hashlib").sha256(
                registration_key.encode("utf-8")
            ).hexdigest()[:12],
        )

        _queue_registration_otp(
            email=email,
            delivery_key=delivery_key,
            registration_id=registration_id,
        )
        logger.info("Registration OTP task queued successfully.")

        cached_data = cache.get(registration_key)

        logger.info(
            "Registration cache after queue: exists=%s, type=%s",
            cached_data is not None,
            type(cached_data).__name__,
        )

    except PendingRegistrationAlreadyExistsError:
        if delivery_saved:
            cache.delete(delivery_key)

        raise

    except Exception as exc:
        if registration_saved:
            logger.exception(
            "Registration initialization failed; cache cleanup started."
)
            cache.delete(registration_key)

        if delivery_saved:
            cache.delete(delivery_key)

        logger.exception("Registration initialization failed.")

        raise ApplicationError(
            message="Could not initiate user registration."
        ) from exc

    return {
        "email": email,
        "message": "Verification code has been queued for delivery.",
        "expires_in": REGISTRATION_TTL,
    }
