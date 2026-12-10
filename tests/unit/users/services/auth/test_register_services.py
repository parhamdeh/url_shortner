# tests/unit/users/services/auth/test_register_services.py
"""Unit tests for register_user service.

All tests are synchronous. register_user is a plain sync function;
it enqueues a Celery task via deliver_message.delay (a sync call).
Marking these tests async would be incorrect and misleading.
"""
from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app.users.exceptions.otp_exceptions import (
    PendingRegistrationAlreadyExistsError,
)
from app.users.services.auth.register_services import (
    OTP_DELIVERY_KEY_PREFIX,
    REGISTRATION_TTL,
    OTP_TTL,
    register_user,
)
from app.users.services.auth.utils_services import build_registration_key, hash_otp
from app.utils.exceptions.app import ApplicationError
from app.utils.types.auth_types import AuthRegisterTypes

pytestmark = pytest.mark.unit

MODULE = "app.users.services.auth.register_services"

FIXED_OTP = "123456"


def _make_input(
    *,
    email: str = "User@Example.COM",
    username: str = "alice",
    last_name: str = "Smith",
    password: str = "S3cret-Pass!",
    birth_date: date | None = date(1990, 1, 1),
) -> AuthRegisterTypes:
    return AuthRegisterTypes(
        email=email,
        username=username,
        last_name=last_name,
        password=password,
        birth_date=birth_date,
    )


@pytest.fixture()
def mock_cache() -> MagicMock:
    """Mock the module-local ``cache`` reference in register_services."""
    fake = MagicMock(name="cache")
    fake.set.return_value = True
    fake.add.return_value = True
    fake.get.return_value = {"some": "data"}
    fake.delete.return_value = True
    with patch(f"{MODULE}.cache", fake):
        yield fake


@pytest.fixture()
def mock_deliver() -> MagicMock:
    """Mock the module-local ``deliver_message`` Celery task object."""
    fake = MagicMock(name="deliver_message")
    fake.delay = MagicMock(name="deliver_message.delay")
    with patch(f"{MODULE}.deliver_message", fake):
        yield fake


@pytest.fixture()
def fixed_otp() -> MagicMock:
    """Deterministic OTP so assertions on hashed values are stable."""
    with patch(f"{MODULE}._generate_otp", return_value=FIXED_OTP) as mock:
        yield mock


def _expected_email(input_data: AuthRegisterTypes) -> str:
    return input_data.email.strip().lower()


# ---------------------------------------------------------------------------
# Success path
# ---------------------------------------------------------------------------


def test_register_user_returns_expected_payload(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    data = _make_input()

    result = register_user(data)

    assert result == {
        "email": "user@example.com",
        "message": "Verification code has been queued for delivery.",
        "expires_in": REGISTRATION_TTL,
    }


def test_register_user_stores_delivery_payload_with_ttl(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    register_user(_make_input())

    set_calls = mock_cache.set.call_args_list
    delivery_call = next(
        c for c in set_calls if c.args[0].startswith(OTP_DELIVERY_KEY_PREFIX)
    )
    assert delivery_call.args[1] == FIXED_OTP
    assert delivery_call.kwargs["timeout"] == OTP_TTL


def test_register_user_never_stores_plaintext_password(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    plaintext = "S3cret-Pass!"
    register_user(_make_input(password=plaintext))

    add_call = mock_cache.add.call_args
    stored = add_call.args[1]
    assert "password" in stored
    assert stored["password"] != plaintext
    assert plaintext not in repr(stored)


def test_register_user_stores_hashed_otp_not_plaintext(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    data = _make_input()
    register_user(data)

    stored = mock_cache.add.call_args.args[1]
    assert "otp_hash" in stored
    assert stored["otp_hash"] == hash_otp(email=_expected_email(data), otp=FIXED_OTP)
    assert FIXED_OTP not in repr(stored)


def test_register_user_queues_delivery_via_celery(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    data = _make_input()
    register_user(data)

    mock_deliver.delay.assert_called_once()
    kwargs = mock_deliver.delay.call_args.kwargs
    assert kwargs["channel"] == "email"
    assert kwargs["recipient"] == "user@example.com"
    assert kwargs["template"] == "registration_otp"
    assert "delivery_key" in kwargs["context"]
    assert kwargs["idempotency_key"].startswith("registration:")


def test_register_user_uses_registration_id_in_idempotency_key(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    register_user(_make_input(email="a@example.com"))
    register_user(_make_input(email="b@example.com"))

    keys = [c.kwargs["idempotency_key"] for c in mock_deliver.delay.call_args_list]
    assert len(keys) == 2
    assert keys[0] != keys[1]


def test_register_user_normalizes_email(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    data = _make_input(email="  MiXeD@Example.COM  ")
    result = register_user(data)

    assert result["email"] == "mixed@example.com"
    expected_key = build_registration_key("mixed@example.com")
    assert mock_cache.add.call_args.args[0] == expected_key


def test_register_user_birth_date_none_is_serialized_as_none(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    register_user(_make_input(birth_date=None))

    stored = mock_cache.add.call_args.args[1]
    assert stored["birth_date"] is None


def test_register_user_does_not_delete_on_success(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    register_user(_make_input())
    mock_cache.delete.assert_not_called()


# ---------------------------------------------------------------------------
# Failure paths
# ---------------------------------------------------------------------------


def test_register_user_raises_when_delivery_cache_set_returns_false(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    mock_cache.set.return_value = False

    with pytest.raises(ApplicationError) as exc_info:
        register_user(_make_input())

    assert "Could not initiate user registration" in exc_info.value.message
    mock_cache.add.assert_not_called()
    mock_deliver.delay.assert_not_called()


def test_register_user_raises_when_pending_already_exists(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    mock_cache.add.return_value = False

    with pytest.raises(PendingRegistrationAlreadyExistsError):
        register_user(_make_input())

    mock_deliver.delay.assert_not_called()
    # Delivery payload must be cleaned up to avoid orphaned plaintext OTP.
    deleted = [c.args[0] for c in mock_cache.delete.call_args_list]
    assert any(k.startswith(OTP_DELIVERY_KEY_PREFIX) for k in deleted)


def test_register_user_cleans_up_on_delivery_task_failure(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    mock_deliver.delay.side_effect = RuntimeError("broker down")

    with pytest.raises(ApplicationError) as exc_info:
        register_user(_make_input())

    assert "Could not initiate user registration" in exc_info.value.message
    deleted = [c.args[0] for c in mock_cache.delete.call_args_list]
    assert any(k.startswith(OTP_DELIVERY_KEY_PREFIX) for k in deleted)
    assert any(k.startswith("users:registration:") for k in deleted)


def test_register_user_wraps_generic_exception_as_application_error(
    mock_cache: MagicMock, mock_deliver: MagicMock, fixed_otp: MagicMock
) -> None:
    mock_cache.set.side_effect = ValueError("unexpected")

    with pytest.raises(ApplicationError) as exc_info:
        register_user(_make_input())

    assert isinstance(exc_info.value.__cause__, ValueError)
    assert "Could not initiate user registration" in exc_info.value.message