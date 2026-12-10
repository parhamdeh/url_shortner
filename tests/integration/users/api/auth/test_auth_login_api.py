# tests/integration/users/api/auth/test_auth_login_api.py
"""Integration tests for POST /api/users/auth/login/.

Synchronous. APIClient and APITestCase are synchronous; the view is a
plain DRF APIView with no async def.

LoginApi does NOT override renderer_classes, so its success response is
the raw JSONRenderer output: {"access_token", "refresh_token"}.
Error responses come from custom_exception_handler and are shaped as
{"message", "error_code", "errors"} — note ``message``, not ``msg``,
because CustomResponseRenderer is not applied on this view.

Tests use the real URL path (derived from the actual URLconf) instead of
reverse(), because the ``auth`` namespace is not registered in this
project's URLconf.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from app.users.models import User

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

LOGIN_URL_PATH = "/api/users/auth/login/"

EMAIL = "login.user@example.com"
PASSWORD = "Strong-Pass-123!"


@pytest.fixture()
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture()
def existing_user() -> User:
    """Create a real user with a hashed password via the manager.

    Assumes UserManager provides create_user (standard Django). If the
    project uses a custom manager without create_user, this fixture must
    be adjusted — production code is not touched.
    """
    return User.objects.create_user(
        email=EMAIL,
        username="loginuser",
        last_name="Doe",
        password=PASSWORD,
    )


def _post(client: APIClient, payload: dict[str, Any]):
    return client.post(LOGIN_URL_PATH, data=payload, format="json")


# ---------------------------------------------------------------------------
# Success
# ---------------------------------------------------------------------------


def test_login_returns_200_and_tokens_on_valid_credentials(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": PASSWORD})

    assert response.status_code == 200
    body = response.json()
    # LoginApi uses default JSONRenderer -> raw keys, no envelope.
    assert set(body.keys()) == {"access_token", "refresh_token"}
    assert isinstance(body["access_token"], str) and body["access_token"]
    assert isinstance(body["refresh_token"], str) and body["refresh_token"]


def test_login_normalizes_email_case(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(
        api_client, {"email": EMAIL.upper(), "password": PASSWORD}
    )
    assert response.status_code == 200


def test_login_tokens_are_valid_jwts(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": PASSWORD})
    body = response.json()

    from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

    access = AccessToken(body["access_token"])
    refresh = RefreshToken(body["refresh_token"])
    # SimpleJWT stores user_id as a string.
    assert int(access["user_id"]) == existing_user.id
    assert int(refresh["user_id"]) == existing_user.id


def test_login_does_not_create_new_user(
    api_client: APIClient, existing_user: User
) -> None:
    before = User.objects.count()
    _post(api_client, {"email": EMAIL, "password": PASSWORD})
    assert User.objects.count() == before


# ---------------------------------------------------------------------------
# Invalid credentials
# ---------------------------------------------------------------------------


def test_login_returns_400_on_wrong_password(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": "Wrong-Pass!"})

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "application_error"
    # JSONRenderer -> "message" (not "msg").
    assert body["message"] == "Invalid email or password."


def test_login_returns_400_on_unknown_email(api_client: APIClient) -> None:
    response = _post(
        api_client, {"email": "nobody@example.com", "password": PASSWORD}
    )
    assert response.status_code == 400
    assert response.json()["message"] == "Invalid email or password."


def test_login_error_message_is_identical_for_unknown_email_and_wrong_password(
    api_client: APIClient, existing_user: User
) -> None:
    """Anti-enumeration: both failure modes must produce the same message."""
    unknown = _post(
        api_client, {"email": "nobody@example.com", "password": PASSWORD}
    ).json()
    wrong_pw = _post(
        api_client, {"email": EMAIL, "password": "Wrong-Pass!"}
    ).json()

    assert unknown["message"] == wrong_pw["message"]
    assert unknown["error_code"] == wrong_pw["error_code"]


# ---------------------------------------------------------------------------
# Serializer validation
# ---------------------------------------------------------------------------


def test_login_returns_400_when_email_missing(api_client: APIClient) -> None:
    response = _post(api_client, {"password": PASSWORD})
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "validation_error"
    assert "email" in body["errors"]


def test_login_returns_400_when_password_missing(api_client: APIClient) -> None:
    response = _post(api_client, {"email": EMAIL})
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "validation_error"
    assert "password" in body["errors"]


def test_login_returns_400_when_email_invalid_format(
    api_client: APIClient,
) -> None:
    response = _post(api_client, {"email": "not-an-email", "password": PASSWORD})
    assert response.status_code == 400
    assert "email" in response.json()["errors"]


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------


def test_login_response_does_not_contain_password(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": PASSWORD})
    raw = response.content.decode()
    assert PASSWORD not in raw
    assert "password" not in raw


def test_login_response_does_not_leak_user_fields(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": PASSWORD})
    body = response.json()
    # AuthTokenResponseSerializer only exposes tokens.
    assert "user" not in body
    assert "id" not in body
    assert "email" not in body


# ---------------------------------------------------------------------------
# Anonymous access
# ---------------------------------------------------------------------------


def test_login_allows_anonymous_users(
    api_client: APIClient, existing_user: User
) -> None:
    response = _post(api_client, {"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# Throttle (AnonRateThrottle reads "anon" rate from settings)
# ---------------------------------------------------------------------------


@pytest.mark.throttle
def test_login_throttles_after_configured_rate(api_client: APIClient) -> None:
    from django.conf import settings

    rate = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}).get("anon")
    if not rate:
        pytest.skip("anon throttle rate not configured")

    limit = int(rate.split("/")[0])
    cache.clear()

    statuses = [
        _post(
            api_client,
            {"email": "x@example.com", "password": "wrong"},
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[-1] == 429, f"statuses: {statuses}"