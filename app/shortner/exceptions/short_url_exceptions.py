"""Exceptions for short URL operations."""
from __future__ import annotations

from rest_framework import status

from app.utils.exceptions.app import ApplicationError


class ShortURLNotFoundError(ApplicationError):
    """Raised when a short URL does not exist or is not owned by the user."""

    default_code = "short_url_not_found"
    default_status_code = status.HTTP_404_NOT_FOUND


class ShortCodeAlreadyExistsError(ApplicationError):
    """Raised when a short code is already in use."""

    default_code = "short_code_already_exists"
    default_status_code = status.HTTP_400_BAD_REQUEST


class InvalidShortCodeError(ApplicationError):
    """Raised when a short code does not match the required format."""

    default_code = "invalid_short_code"
    default_status_code = status.HTTP_400_BAD_REQUEST


class ShortURLCreationError(ApplicationError):
    """Raised when short URL creation fails unexpectedly."""

    default_code = "short_url_creation_failed"
    default_status_code = status.HTTP_400_BAD_REQUEST