
from app.utils.exceptions.app import ApplicationError
from rest_framework import status


class OTPError(ApplicationError):
    """Base exception for OTP-related errors."""


class InvalidOTPError(OTPError):
    """Raised when the submitted OTP code is incorrect."""


class ExpiredOTPError(OTPError):
    """Raised when the OTP has expired."""


class OTPAttemptsExceededError(OTPError):
    """Raised when the maximum number of OTP attempts is exceeded."""


class OTPResendCooldownError(OTPError):
    """Raised when an OTP resend is requested too early."""


class OTPRateLimitExceededError(OTPError):
    """Raised when the OTP request rate limit is exceeded."""


class OTPGenerationError(OTPError):
    """Raised when generating an OTP fails."""


class PendingRegistrationNotFoundError(ApplicationError):
    """Raised when pending registration does not exist or has expired."""

    default_code = "pending_registration_not_found"
    default_status_code = status.HTTP_404_NOT_FOUND


class PendingRegistrationExpiredError(OTPError):
    """Raised when pending registration data has expired."""


class OTPAlreadyVerifiedError(OTPError):
    """Raised when an already verified OTP is used again."""


class PendingRegistrationAlreadyExistsError(OTPError):
    """Raised when an active pending registration already exists."""
