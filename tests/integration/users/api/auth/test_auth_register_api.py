# tests/integration/users/api/auth/test_auth_register_api.py
"""Integration tests for POST /auth/register/.

Synchronous. APIClient and APITestCase are synchronous and correct here;
the view is a plain DRF APIView with no async def.

Only the external Celery task is mocked. The full serializer -> service ->
cache path is exercised for real, backed by the test Redis.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from app.users.models import User
from app.users.services.auth.utils_services import build_registration_key
from app.users.services.auth.register_services import OTP_DELIVERY_KEY_PREFIX

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

REGISTER_URL_NAME = "api:users:auth:register"
REGISTER_URL_PATH = "/api/users/auth/register/"

VALID_PAYLOAD = {
    "email": "New.User@Example.COM",
    "username": "newuser",
    "last_name": "Doe",
    "password": "Strong-Pass-123!",
    "confirm_password": "Strong-Pass-123!",
}


@pytest.fixture()
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture()
def mock_deliver():
    with patch(
        "app.users.services.auth.register_services.deliver_message"
    ) as mock:
        yield mock


def _post(client: APIClient, payload: dict, **extra):
    return client.post(REGISTER_URL_PATH, data=payload, format="json", **extra)


# ---------------------------------------------------------------------------
# URL resolution
# ---------------------------------------------------------------------------


def test_register_url_resolves() -> None:
    assert reverse(REGISTER_URL_NAME) == REGISTER_URL_PATH


# ---------------------------------------------------------------------------
# Success
# ---------------------------------------------------------------------------


def test_register_returns_202_with_wrapped_envelope(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(api_client, VALID_PAYLOAD)

    assert response.status_code == 202
    body = response.json()
    assert body["code"] == 202
    assert body["msg"] == "Success"
    assert body["error_code"] is None
    assert body["errors"] is None
    assert body["data"] == {
        "email": "new.user@example.com",
        "message": "Verification code has been queued for delivery.",
        "expires_in": 300,
    }


def test_register_does_not_create_user_yet(
    api_client: APIClient, mock_deliver
) -> None:
    _post(api_client, VALID_PAYLOAD)

    assert User.objects.count() == 0


def test_register_stores_pending_registration_in_cache(
    api_client: APIClient, mock_deliver
) -> None:
    from django.core.cache import cache

    _post(api_client, VALID_PAYLOAD)

    key = build_registration_key("new.user@example.com")
    stored = cache.get(key)
    assert isinstance(stored, dict)
    assert "otp_hash" in stored
    assert stored["email"] == "new.user@example.com"
    assert "password" in stored and stored["password"].startswith("pbkdf2_")


def test_register_queues_celery_delivery(
    api_client: APIClient, mock_deliver
) -> None:
    _post(api_client, VALID_PAYLOAD)
    mock_deliver.delay.assert_called_once()
    kwargs = mock_deliver.delay.call_args.kwargs
    assert kwargs["channel"] == "email"
    assert kwargs["recipient"] == "new.user@example.com"
    assert kwargs["context"]["delivery_key"].startswith(OTP_DELIVERY_KEY_PREFIX)


def test_register_response_never_contains_plaintext_secrets(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(api_client, VALID_PAYLOAD)
    raw = response.content.decode()
    assert "Strong-Pass-123!" not in raw
    assert "password" not in raw
    assert "otp" not in raw.lower()


def test_register_normalizes_email_in_cache_key(
    api_client: APIClient, mock_deliver
) -> None:
    from django.core.cache import cache

    _post(api_client, {**VALID_PAYLOAD, "email": "MiXeD@Example.COM"})

    assert cache.get(build_registration_key("mixed@example.com")) is not None


# ---------------------------------------------------------------------------
# Serializer validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("missing", "field"),
    [
        ("email", "email"),
        ("username", "username"),
        ("last_name", "last_name"),
        ("password", "password"),
    ],
)
def test_register_rejects_missing_required_field(
    api_client: APIClient, mock_deliver, missing: str, field: str
) -> None:
    payload = {k: v for k, v in VALID_PAYLOAD.items() if k != missing}
    response = _post(api_client, payload)

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "validation_error"
    assert field in body["errors"]
    mock_deliver.delay.assert_not_called()


def test_register_rejects_invalid_email(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(api_client, {**VALID_PAYLOAD, "email": "not-an-email"})
    assert response.status_code == 400
    assert "email" in response.json()["errors"]


def test_register_rejects_password_mismatch(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(
        api_client,
        {**VALID_PAYLOAD, "confirm_password": "Different-Pass-123!"},
    )
    assert response.status_code == 400
    assert "confirm_password" in response.json()["errors"]


def test_register_rejects_short_password(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(
        api_client,
        {**VALID_PAYLOAD, "password": "short", "confirm_password": "short"},
    )
    assert response.status_code == 400
    assert "password" in response.json()["errors"]


def test_register_rejects_password_failing_django_validators(
    api_client: APIClient, mock_deliver
) -> None:
    # "12345678" passes min_length but fails Django's numeric-only validator.
    response = _post(
        api_client,
        {
            **VALID_PAYLOAD,
            "password": "12345678",
            "confirm_password": "12345678",
        },
    )
    assert response.status_code == 400


def test_register_rejects_invalid_birth_date_format(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(api_client, {**VALID_PAYLOAD, "birth_date": "not-a-date"})
    assert response.status_code == 400
    assert "birth_date" in response.json()["errors"]


def test_register_accepts_null_birth_date(
    api_client: APIClient, mock_deliver
) -> None:
    response = _post(api_client, {**VALID_PAYLOAD, "birth_date": None})
    assert response.status_code == 202


def test_register_rejects_existing_email(
    api_client: APIClient, mock_deliver
) -> None:
    User.objects.create(
        email="new.user@example.com",
        username="existing",
        last_name="X",
        password="x",
    )
    response = _post(api_client, VALID_PAYLOAD)
    assert response.status_code == 400
    assert "email" in response.json()["errors"]
    mock_deliver.delay.assert_not_called()


def test_register_rejects_existing_username_case_insensitive(
    api_client: APIClient, mock_deliver
) -> None:
    User.objects.create(
        email="other@example.com",
        username="NewUser",
        last_name="X",
        password="x",
    )
    response = _post(api_client, VALID_PAYLOAD)
    assert response.status_code == 400
    assert "username" in response.json()["errors"]
    mock_deliver.delay.assert_not_called()


# ---------------------------------------------------------------------------
# Pending-registration collision
# ---------------------------------------------------------------------------


def test_register_returns_400_when_pending_registration_already_exists(
    api_client: APIClient, mock_deliver
) -> None:
    first = _post(api_client, VALID_PAYLOAD)
    assert first.status_code == 202

    second = _post(api_client, VALID_PAYLOAD)
    assert second.status_code == 400
    body = second.json()
    assert body["error_code"] == "application_error"
    assert body["msg"] == "An active registration already exists."
    # Only one Celery enqueue should have happened.
    assert mock_deliver.delay.call_count == 1


# ---------------------------------------------------------------------------
# Anonymous access
# ---------------------------------------------------------------------------


def test_register_allows_anonymous_users(
    api_client: APIClient, mock_deliver
) -> None:
    assert not api_client.handler._force_user  # sanity: not forced
    response = _post(api_client, VALID_PAYLOAD)
    assert response.status_code == 202


# ---------------------------------------------------------------------------
# Throttle (PublicThrottle = 10/minute)
# ---------------------------------------------------------------------------


@pytest.mark.throttle
def test_register_throttles_after_ten_requests(
    api_client: APIClient, mock_deliver
) -> None:
    from django.core.cache import cache

    # Clear throttle state so this test is independent.
    cache.clear()

    statuses = []
    for i in range(11):
        # Unique email per request to avoid PendingRegistrationAlreadyExists.
        payload = {**VALID_PAYLOAD, "email": f"user{i}@example.com",
                   "username": f"user{i}"}
        statuses.append(_post(api_client, payload).status_code)

    assert statuses[:10] == [202] * 10
    assert statuses[10] == 429