

from __future__ import annotations

from typing import Any

from rest_framework import status


class ApplicationError(Exception):
    """
    Base exception for all application-level errors.

    Attributes:
        message: Human-readable error description.
        code: Machine-readable error identifier.
        status_code: HTTP response status code.
        extra: Additional non-sensitive error metadata.
    """

    default_code = "application_error"
    default_status_code = status.HTTP_400_BAD_REQUEST

    def __init__(
        self,
        message: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)

        self.message = message
        self.code = self.default_code
        self.status_code = self.default_status_code
        self.extra = extra or {}
