"""Write services for ShortURL."""
from __future__ import annotations

import secrets
import string
from datetime import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from app.shortner.exceptions.short_url_exceptions import (
    InvalidShortCodeError,
    ShortCodeAlreadyExistsError,
    ShortURLCreationError,
    ShortURLNotFoundError,
)
from app.shortner.models import ShortURL, short_code_validator
from app.shortner.selectors.short_url_selectors import (
    get_user_short_url_by_code,
)

ALPHABET = string.ascii_lowercase + string.digits
DEFAULT_CODE_LENGTH = 7
MAX_GENERATION_ATTEMPTS = 5


def _generate_short_code() -> str:
    """Generate a cryptographically secure short code."""
    return "".join(secrets.choice(ALPHABET) for _ in range(DEFAULT_CODE_LENGTH))


def _validate_short_code(code: str) -> None:
    try:
        short_code_validator(code)
    except ValidationError as exc:
        raise InvalidShortCodeError(
            message=str(_("Invalid short code format.")),
            extra={"field": "short_code", "errors": exc.messages},
        ) from exc


def _validate_expires_at(expires_at: datetime | None) -> None:
    if expires_at is None:
        return
    if expires_at <= timezone.now():
        raise ShortURLCreationError(
            message=str(_("Expiration date must be in the future.")),
            extra={"field": "expires_at"},
        )


def create_short_url(
    *,
    user,
    original_url: str,
    short_code: str | None = None,
    expires_at: datetime | None = None,
    is_active: bool = True,
) -> ShortURL:
    """Create a new ShortURL for the given user."""
    _validate_expires_at(expires_at)

    if short_code is not None:
        _validate_short_code(short_code)
        if ShortURL.objects.filter(short_code=short_code).exists():
            raise ShortCodeAlreadyExistsError(
                message=str(_("This short code is already in use.")),
                extra={"field": "short_code"},
            )

    attempts = 0
    while attempts < MAX_GENERATION_ATTEMPTS:
        code = short_code or _generate_short_code()
        try:
            with transaction.atomic():
                return ShortURL.objects.create(
                    user=user,
                    original_url=original_url,
                    short_code=code,
                    expires_at=expires_at,
                    is_active=is_active,
                )
        except IntegrityError as exc:
            if short_code is not None:
                raise ShortCodeAlreadyExistsError(
                    message=str(_("This short code is already in use.")),
                    extra={"field": "short_code"},
                ) from exc
            attempts += 1
            if attempts >= MAX_GENERATION_ATTEMPTS:
                raise ShortURLCreationError(
                    message=str(_("Could not generate a unique short code."))
                ) from exc

    raise ShortURLCreationError(  # pragma: no cover
        message=str(_("Could not generate a unique short code."))
    )


def update_short_url(
    *,
    user,
    short_code: str,
    original_url: str | None = None,
    expires_at: datetime | None = None,
    is_active: bool | None = None,
) -> ShortURL:
    """Update a ShortURL owned by the user."""
    url = get_user_short_url_by_code(user=user, short_code=short_code)
    if url is None:
        raise ShortURLNotFoundError(
            message=str(_("Short URL not found.")),
        )

    if expires_at is not None:
        _validate_expires_at(expires_at)

    if original_url is not None:
        url.original_url = original_url
    if expires_at is not None:
        url.expires_at = expires_at
    if is_active is not None:
        url.is_active = is_active

    url.save()
    return url


def delete_short_url(*, user, short_code: str) -> None:
    """Delete a ShortURL owned by the user."""
    url = get_user_short_url_by_code(user=user, short_code=short_code)
    if url is None:
        raise ShortURLNotFoundError(
            message=str(_("Short URL not found.")),
        )
    url.delete()