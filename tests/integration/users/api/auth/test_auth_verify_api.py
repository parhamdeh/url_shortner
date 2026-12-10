# tests/integration/users/api/auth/test_auth_verify_api.py
"""Integration tests for POST /auth/verify-registration/.

Synchronous. VerifyRegistrationOTPApi has no renderer_classes override,
so responses are NOT wrapped in CustomResponseRenderer's envelope.
They are raw JSONRenderer output (with custom_exception_handler shaping
error responses).

Real Redis lock, real Postgres, real SimpleJWT. Only external Celery
delivery is mocked (deliver_message), because we do not send real email.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from app.users.models import User
from app.users.services.auth.register_services import (
    OTP_DELIVERY_KEY_PREFIX,
    register_user,
)
from app.users.services.auth.utils_services import build_registration_key
from app.utils.types.auth_types import AuthRegisterTypes

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

VERIFY_URL_NAME = "api:users:auth:verify-registration"
VERIFY_URL_PATH = "/api/users/auth/verify-registration/"

EMAIL = "verify.user@example.com"
OTP = "654321"


def _seed_pending_registration(
    *, email: str = EMAIL, otp: str = OTP, birth_date=None
) -> None:
    """Seed a real pending registration through the real register_user.

    We patch deliver_message (external Celery) and pin _generate_otp to
    a known value so the test knows the OTP without extracting it.
    """
    with patch(
        "app.users.services.auth.register_services.deliver_message"
    ), patch(
        "app.users.services.auth.register_services._generate_otp",
        return_value=otp,
    ):
        register_user(
            AuthRegisterTypes(
                email=email,
                username="verifyuser",
                last_name="Doe",
                password="Strong-Pass-123!",
                birth_date=birth_date,
            )
        )


@pytest.fixture()
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture()
def mock_deliver():
    with patch(
        "app.users.services.auth.register_services.deliver_message"
    ):
        yield


# ---------------------------------------------------------------------------
# URL resolution
# ---------------------------------------------------------------------------


def test_verify_url_resolves() -> None:
    assert reverse(VERIFY_URL_NAME) == VERIFY_URL_PATH


# ---------------------------------------------------------------------------
# Success — full pipeline
# ---------------------------------------------------------------------------


def test_verify_success_returns_201_and_raw_body(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()

    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )

    assert response.status_code == 201
    body = response.json()
    # No CustomResponseRenderer on this view -> raw keys.
    assert set(body.keys()) == {"access", "refresh", "user"}
    assert isinstance(body["access"], str) and body["access"]
    assert isinstance(body["refresh"], str) and body["refresh"]
    assert set(body["user"].keys()) == {
        "id",
        "email",
        "username",
        "last_name",
        "birth_date",
    }
    assert body["user"]["email"] == EMAIL


def test_verify_success_creates_user_in_database(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()
    assert User.objects.count() == 0

    api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )

    assert User.objects.count() == 1
    user = User.objects.get()
    assert user.email == EMAIL
    assert user.username == "verifyuser"
    assert user.password.startswith("pbkdf2_")


def test_verify_success_deletes_pending_registration(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()

    api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )

    assert cache.get(build_registration_key(EMAIL)) is None


def test_verify_does_not_delete_delivery_payload(
    api_client: APIClient, mock_deliver
) -> None:
    """Documented behavior: verify does NOT delete the delivery key.

    The delivery key expires via its 300s TTL. If the service is later
    changed to delete it, this test must be updated deliberately.
    """
    _seed_pending_registration()

    from django_redis import get_redis_connection
    client = get_redis_connection("default")
    delivery_keys_before = list(
        client.scan_iter(match=f"*{OTP_DELIVERY_KEY_PREFIX}*")
    )
    assert delivery_keys_before, "expected at least one delivery key"

    api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )

    remaining = list(client.scan_iter(match=f"*{OTP_DELIVERY_KEY_PREFIX}*"))
    assert len(remaining) == len(delivery_keys_before)
    
def test_verify_tokens_are_valid_jwts(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()

    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )
    body = response.json()

    from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

    access = AccessToken(body["access"])
    refresh = RefreshToken(body["refresh"])
    assert int(access["user_id"]) == User.objects.get().id
    assert int(refresh["user_id"]) == User.objects.get().id


# ---------------------------------------------------------------------------
# Serializer validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"otp": OTP}, "email"),
        ({"email": EMAIL}, "otp"),
        ({"email": "not-an-email", "otp": OTP}, "email"),
    ],
)
def test_verify_rejects_bad_payload(
    api_client: APIClient, mock_deliver, payload: dict, field: str
) -> None:
    response = api_client.post(VERIFY_URL_PATH, payload, format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "validation_error"
    assert field in body["errors"]


@pytest.mark.parametrize("otp", ["12345", "1234567", "abcdef", "12٣٤٥٦"])
def test_verify_rejects_otp_with_bad_format(
    api_client: APIClient, mock_deliver, otp: str
) -> None:
    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": otp}, format="json"
    )
    assert response.status_code == 400
    assert "otp" in response.json()["errors"]


# ---------------------------------------------------------------------------
# Business failures
# ---------------------------------------------------------------------------


def test_verify_returns_404_when_registration_missing(
    api_client: APIClient, mock_deliver
) -> None:
    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )
    assert response.status_code == 404
    body = response.json()
    assert body["error_code"] == "pending_registration_not_found"


def test_verify_returns_400_on_wrong_otp(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration(otp="999999")
    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": "000000"}, format="json"
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "application_error"
    assert body["message"] == "The submitted OTP is invalid."
    # Attempts incremented, not deleted.
    stored = cache.get(build_registration_key(EMAIL))
    assert stored is not None
    assert stored["attempts"] == 1
    assert User.objects.count() == 0


def test_verify_returns_400_after_max_attempts(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration(otp="999999")
    for _ in range(4):
        api_client.post(
            VERIFY_URL_PATH, {"email": EMAIL, "otp": "000000"}, format="json"
        )

    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": "000000"}, format="json"
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "application_error"
    assert "Maximum OTP verification attempts exceeded." == body["message"]
    assert cache.get(build_registration_key(EMAIL)) is None
    assert User.objects.count() == 0


def test_verify_wrong_email_against_stored_returns_404(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration(email="owner@example.com", otp=OTP)

    response = api_client.post(
        VERIFY_URL_PATH, {"email": "attacker@example.com", "otp": OTP},
        format="json",
    )
    assert response.status_code == 404
    assert response.json()["error_code"] == "pending_registration_not_found"
    assert User.objects.count() == 0


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------


def test_verify_response_never_contains_otp_or_hash(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()
    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )
    raw = response.content.decode()
    assert OTP not in raw
    assert "otp_hash" not in raw
    assert "password" not in raw


def test_verify_does_not_leak_other_users_data_on_missing_registration(
    api_client: APIClient, mock_deliver
) -> None:
    User.objects.create(
        email="victim@example.com",
        username="victim",
        last_name="V",
        password="pbkdf2_sha256$dummy$hash",
    )
    response = api_client.post(
        VERIFY_URL_PATH, {"email": "victim@example.com", "otp": OTP},
        format="json",
    )
    assert response.status_code == 404
    assert "victim" not in response.content.decode()


# ---------------------------------------------------------------------------
# Anonymous access
# ---------------------------------------------------------------------------


def test_verify_allows_anonymous_users(
    api_client: APIClient, mock_deliver
) -> None:
    _seed_pending_registration()
    response = api_client.post(
        VERIFY_URL_PATH, {"email": EMAIL, "otp": OTP}, format="json"
    )
    assert response.status_code == 201


# ---------------------------------------------------------------------------
# Throttle (AnonRateThrottle reads "anon" rate)
# ---------------------------------------------------------------------------


@pytest.mark.throttle
def test_verify_throttles_after_configured_rate(
    api_client: APIClient, mock_deliver
) -> None:
    from django.conf import settings

    rate = settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}).get("anon")
    if not rate:
        pytest.skip("anon throttle rate not configured")
    # "10/minute" -> 11th request should throttle.
    limit = int(rate.split("/")[0])

    cache.clear()
    statuses = []
    for _ in range(limit + 1):
        statuses.append(
            api_client.post(
                VERIFY_URL_PATH, {"email": "x@example.com", "otp": "000000"},
                format="json",
            ).status_code
        )
    assert statuses[-1] == 429