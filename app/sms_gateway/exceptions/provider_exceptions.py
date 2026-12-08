
from app.utils.exceptions.app import ApplicationError


class SMSGatewayError(ApplicationError):
    """Base exception for SMS gateway errors."""


class SMSProviderUnavailableError(SMSGatewayError):
    """Raised when the SMS provider is unavailable."""


class SMSDeliveryError(SMSGatewayError):
    """Raised when the SMS provider fails to deliver a message."""


class SMSConfigurationError(SMSGatewayError):
    """Raised when SMS gateway configuration is invalid."""


class SMSInvalidRecipientError(SMSGatewayError):
    """Raised when the recipient phone number is invalid."""


class SMSAuthenticationError(SMSGatewayError):
    """Raised when SMS gateway authentication fails."""


class SMSQuotaExceededError(SMSGatewayError):
    """Raised when the SMS provider quota is exhausted."""


class PermanentDeliveryError(ApplicationError):
    """Raised when message delivery fails permanently."""


class RetryableDeliveryError(ApplicationError):
    """Raised when message delivery fails temporarily."""