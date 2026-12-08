
"""Application-facing messaging service."""

from __future__ import annotations

from typing import Any

from app.sms_gateway.factory import MessageSenderFactory
from app.sms_gateway.interfaces import MessagePayload


class MessagingService:
    """
    Application-facing service for message delivery.

    This service is independent of specific SMS or email providers.
    Provider selection is delegated to MessageSenderFactory.
    """

    def __init__(
        self,
        factory: MessageSenderFactory | None = None,
    ) -> None:
        """Initialize the messaging service with an optional factory."""

        self._factory = factory or MessageSenderFactory()

    def send(
        self,
        *,
        channel: str,
        recipient: str,
        template: str,
        context: dict[str, Any] | None = None,
        subject: str | None = None,
    ) -> None:
        """
        Send a message through the selected provider.

        Args:
            channel: Delivery channel (e.g. sms or email).
            recipient: Destination address or phone number.
            template: Message template identifier.
            context: Template rendering context.
            subject: Optional message subject.

        Raises:
            Provider-specific exceptions should be translated
            into SMS Gateway application exceptions.
        """

        sender = self._factory.get(channel)

        payload = MessagePayload(
            template=template,
            context=dict(context) if context else {},
            subject=subject,
        )

        sender.send(recipient, payload)
