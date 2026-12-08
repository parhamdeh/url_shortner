
from __future__ import annotations

from typing import Any


class ApplicationError(Exception):
    """
    Base exception for all application-level errors.

    Attributes:
        message: Human-readable error description.
        extra: Additional non-sensitive error metadata.
    """

    def __init__(
        self,
        message: str,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)

        self.message = message
        self.extra = extra or {}
