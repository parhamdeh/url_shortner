
"""Factory and registry for message sender strategies."""

from __future__ import annotations

from app.sms_gateway.interfaces import MessageSender
from app.sms_gateway.provider.email import EmailSender
from app.sms_gateway.exceptions.provider_exceptions import SMSConfigurationError


_CHANNEL_SENDERS: dict[str, type[MessageSender]] = {
    "email": EmailSender,
}


class MessageSenderFactory:
    """
    Resolve a message sender based on its logical channel.
    """

    def get(self, channel: str) -> MessageSender:
        """
        Return the sender associated with the requested channel.

        Args:
            channel: Logical delivery channel.

        Returns:
            Configured message sender instance.

        Raises:
            SMSConfigurationError: If the channel is unsupported.
        """

        normalized = channel.strip().lower()

        if normalized == "phone":
            normalized = "sms"

        sender_cls = _CHANNEL_SENDERS.get(normalized)

        if sender_cls is None:
            raise SMSConfigurationError(
                message="Unsupported messaging channel.",
                extra={"channel": normalized},
            )

        return sender_cls()
