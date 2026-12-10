# tests/conftest.py
"""Shared pytest fixtures.

Fixtures are deliberately minimal. Per project rules, no giant fixtures.
"""
from __future__ import annotations

import pytest
from django.core.cache import cache
from django_redis import get_redis_connection


@pytest.fixture(autouse=True)
def _flush_test_cache() -> None:
    """Flush the dedicated test Redis DB before and after every test.

    Autouse to guarantee test isolation. Never touches production Redis
    because test settings point at db 0 on port 6380 with KEY_PREFIX.
    """
    cache.clear()
    yield
    cache.clear()


@pytest.fixture()
def redis_client():
    """Real Redis client used by the verify service lock."""
    return get_redis_connection("default")