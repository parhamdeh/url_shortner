"""Read-only selectors for ShortURL."""
from __future__ import annotations

from django.db.models import QuerySet

from app.shortner.models import ShortURL


def get_user_short_urls(*, user) -> QuerySet[ShortURL]:
    """Return all short URLs owned by the given user."""
    return ShortURL.objects.filter(user=user)


def get_user_short_url_by_code(*, user, short_code: str) -> ShortURL | None:
    """Return a single short URL owned by the user, or None."""
    return ShortURL.objects.filter(user=user, short_code=short_code).first()