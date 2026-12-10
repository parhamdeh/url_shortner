
"""Celery tasks for asynchronous message delivery."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from celery import shared_task
from django.core.cache import cache

from app.sms_gateway.exceptions.provider_exceptions import (
    PermanentDeliveryError,
    RetryableDeliveryError,
)
from app.sms_gateway.service import MessagingService

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
IDEMPOTENCY_TIMEOUT = 300
PROCESSING_TIMEOUT = 120


def _build_idempotency_key(key: str) -> str:
    """
    Build a safe, fixed-length cache key.

    Raw idempotency values are not stored in cache key names.
    """

    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()

    return f"sms_gateway:idempotency:{digest}"


@shared_task(
    bind=True,
    name="app.sms_gateway.tasks.deliver_message",
    max_retries=MAX_RETRIES,
    autoretry_for=(RetryableDeliveryError,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
)
def deliver_message(
    self: Any,
    *,
    channel: str,
    recipient: str,
    template: str,
    context: dict[str, Any] | None = None,
    subject: str | None = None,
    idempotency_key: str | None = None,
) -> None:
    """
    Deliver a message asynchronously.

    Sensitive delivery payloads are retrieved from cache
    instead of being passed through Celery task arguments.

    Args:
        channel: Delivery channel.
        recipient: Message destination.
        template: Message template identifier.
        context: Non-sensitive template context.
        subject: Optional message subject.
        idempotency_key: Unique identifier for this delivery.

    Raises:
        RetryableDeliveryError: When delivery can be retried.
        PermanentDeliveryError: When delivery cannot be retried.
    """

    cache_key: str | None = None

    if idempotency_key:
        cache_key = _build_idempotency_key(idempotency_key)

        acquired = cache.add(
            cache_key,
            "processing",
            timeout=PROCESSING_TIMEOUT,
        )

        if not acquired:
            state = cache.get(cache_key)

            if state == "sent":
                logger.info(
                    "Duplicate message delivery skipped: channel=%s template=%s",
                    channel,
                    template,
                )
                return

            logger.info(
                "Message delivery already processing: channel=%s template=%s",
                channel,
                template,
            )

            raise self.retry(countdown=5)

    payload_context = dict(context or {})

    delivery_key = payload_context.pop("delivery_key", None)

    if delivery_key:
        from django_redis import get_redis_connection

        redis_client = get_redis_connection("default")

        logger.info(
            "Celery Redis configuration: db=%s, host=%s, port=%s",
            redis_client.connection_pool.connection_kwargs.get("db"),
            redis_client.connection_pool.connection_kwargs.get("host"),
            redis_client.connection_pool.connection_kwargs.get("port"),
        )
        code = cache.get(delivery_key)

        if code is None:
            logger.warning(
                "Message delivery payload expired: channel=%s template=%s",
                channel,
                template,
            )

            if cache_key:
                cache.delete(cache_key)

            return

        payload_context["code"] = code

    try:
        MessagingService().send(
            channel=channel,
            recipient=recipient,
            template=template,
            context=payload_context,
            subject=subject,
        )

    except PermanentDeliveryError:
        if cache_key:
            cache.delete(cache_key)

        logger.warning(
            "Permanent message delivery failure: channel=%s template=%s",
            channel,
            template,
        )
        raise

    except RetryableDeliveryError:
        if cache_key:
            cache.delete(cache_key)

        logger.warning(
            "Retryable message delivery failure: channel=%s template=%s retry=%s",
            channel,
            template,
            self.request.retries,
        )
        raise

    except Exception:
        if cache_key:
            cache.delete(cache_key)

        logger.exception(
            "Unexpected message delivery failure: channel=%s template=%s",
            channel,
            template,
        )
        raise

    else:
        if delivery_key:
            cache.delete(delivery_key)

        if cache_key:
            cache.set(
                cache_key,
                "sent",
                timeout=IDEMPOTENCY_TIMEOUT,
            )
