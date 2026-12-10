# tests/unit/users/services/auth/test_verify_services.py
"""Unit tests for verify_registration_otp service.

All synchronous. The service does not use any async API.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from redis.exceptions import LockError, RedisError

from app.users.exceptions.otp_exceptions import (
    InvalidOTPError,
    OTPAttemptsExceededError,
    PendingRegistrationNotFoundError,
)
from app.users.services.auth.utils_services import (
    build_registration_key,
    hash_otp,
    normalize_email,
)
from app.users.services.auth.verify_services import (
    OTP_MAX_ATTEMPTS,
    REGISTRATION_LOCK_PREFIX,
    verify_registration_otp,
)
from app.utils.exceptions.app import ApplicationError
from app.utils.types.auth_types import AuthTokenResultType, AuthVerifyRegistrationOTPInputType
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock, patch

pytestmark = pytest.mark.unit

MODULE = "app.users.services.auth.verify_services"

EMAIL = "user@example.com"
OTP = "123456"
PASSWORD_HASH = "pbkdf2_sha256$dummy$hash"
USER_ID = 42

@pytest.fixture()
def mock_tokens() -> MagicMock:
    with patch(
        f"{MODULE}._generate_auth_tokens",
        return_value=("access-token", "refresh-token"),
    ) as mock:
        yield mock

@pytest.fixture(autouse=True)
def _mock_transaction_atomic():
    """Replace transaction.atomic with a no-op context manager.

    verify_registration_otp wraps user creation in transaction.atomic(),
    but unit tests must not open a real DB connection. This fixture
    installs a plain context manager for every test in this module.

    test_verify_success_creates_user_inside_atomic_block re-patches
    transaction.atomic itself; nested patches compose correctly, so that
    test still observes its own MagicMock while every other test sees
    the no-op.
    """

    @contextmanager
    def _fake_atomic():
        yield

    with patch(f"{MODULE}.transaction.atomic", _fake_atomic):
        yield


def _make_input(*, email: str = EMAIL, otp: str = OTP) -> AuthVerifyRegistrationOTPInputType:
    return AuthVerifyRegistrationOTPInputType(email=email, otp=otp)


def _pending_registration(
    *,
    email: str = EMAIL,
    otp: str = OTP,
    attempts: int = 0,
) -> dict[str, Any]:
    return {
        "email": email,
        "username": "alice",
        "last_name": "Smith",
        "password": PASSWORD_HASH,
        "birth_date": None,
        "otp_hash": hash_otp(email=email, otp=otp),
        "attempts": attempts,
    }


class _FakeLock:
    """Minimal redis-py lock stub. Real lock behavior is tested in integration."""

    def __init__(self, *, acquired: bool = True, acquire_exc: Exception | None = None) -> None:
        self._acquired = acquired
        self._acquire_exc = acquire_exc
        self.released = False

    def acquire(self, blocking: bool = True) -> bool:
        if self._acquire_exc is not None:
            raise self._acquire_exc
        return self._acquired

    def release(self) -> None:
        self.released = True


@pytest.fixture()
def mock_cache() -> MagicMock:
    fake = MagicMock(name="cache")
    fake.ttl.return_value = 200
    fake.set.return_value = True
    fake.delete.return_value = True
    with patch(f"{MODULE}.cache", fake):
        yield fake


@pytest.fixture()
def fake_lock() -> _FakeLock:
    return _FakeLock()


@pytest.fixture()
def mock_redis(fake_lock: _FakeLock) -> MagicMock:
    fake = MagicMock(name="redis")
    fake.lock.return_value = fake_lock
    with patch(f"{MODULE}.get_redis_connection", return_value=fake):
        yield fake


@pytest.fixture()
def mock_create_user() -> MagicMock:
    user = MagicMock(name="User")
    user.id = USER_ID
    fake = MagicMock(return_value=user, name="_create_user")
    with patch(f"{MODULE}._create_user", fake):
        yield fake


@pytest.fixture()
def mock_tokens() -> MagicMock:
    with patch(
        f"{MODULE}._generate_auth_tokens",
        return_value=("access-token", "refresh-token"),
    ) as mock:
        yield mock


# ---------------------------------------------------------------------------
# Success
# ---------------------------------------------------------------------------


def test_verify_success_returns_auth_token_result(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration()

    result = verify_registration_otp(_make_input())

    assert isinstance(result, AuthTokenResultType)
    assert result.access_token == "access-token"
    assert result.refresh_token == "refresh-token"
    assert result.user is mock_create_user.return_value


def test_verify_success_deletes_registration_key(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration()

    verify_registration_otp(_make_input())

    deleted = [c.args[0] for c in mock_cache.delete.call_args_list]
    assert build_registration_key(EMAIL) in deleted


def test_verify_success_releases_lock(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
    fake_lock: _FakeLock,
) -> None:
    mock_cache.get.return_value = _pending_registration()

    verify_registration_otp(_make_input())

    assert fake_lock.released is True


def test_verify_success_creates_user_inside_atomic_block(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration()

    with patch(f"{MODULE}.transaction.atomic") as atomic:
        verify_registration_otp(_make_input())

    atomic.assert_called_once()
    atomic.return_value.__enter__.assert_called_once()
    mock_create_user.assert_called_once()


def test_verify_uses_module_lock_key_prefix(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration()

    verify_registration_otp(_make_input())

    expected_lock_key = (
        f"{REGISTRATION_LOCK_PREFIX}{build_registration_key(EMAIL)}"
    )
    assert mock_redis.lock.call_args.args[0] == expected_lock_key


# ---------------------------------------------------------------------------
# Lock / registration lookup failures
# ---------------------------------------------------------------------------


def test_verify_raises_when_lock_not_acquired(
    mock_cache: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    fake_lock = _FakeLock(acquired=False)
    fake_redis = MagicMock()
    fake_redis.lock.return_value = fake_lock
    with patch(f"{MODULE}.get_redis_connection", return_value=fake_redis):
        with pytest.raises(ApplicationError) as exc_info:
            verify_registration_otp(_make_input())

    assert "already in progress" in exc_info.value.message
    mock_create_user.assert_not_called()
    assert fake_lock.released is False  # finally block still runs


def test_verify_raises_when_registration_missing(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = None

    with pytest.raises(PendingRegistrationNotFoundError):
        verify_registration_otp(_make_input())

    mock_create_user.assert_not_called()


def test_verify_raises_when_registration_not_a_dict(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = "corrupted"

    with pytest.raises(PendingRegistrationNotFoundError):
        verify_registration_otp(_make_input())

    mock_create_user.assert_not_called()


def test_verify_raises_when_stored_email_mismatch(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(email="other@example.com")

    with pytest.raises(PendingRegistrationNotFoundError):
        verify_registration_otp(_make_input())

    mock_create_user.assert_not_called()


# ---------------------------------------------------------------------------
# OTP validation
# ---------------------------------------------------------------------------


def test_verify_raises_when_otp_hash_missing(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    bad = _pending_registration()
    del bad["otp_hash"]
    mock_cache.get.return_value = bad

    with pytest.raises(ApplicationError) as exc_info:
        verify_registration_otp(_make_input())

    assert "Invalid pending registration data" in exc_info.value.message
    mock_create_user.assert_not_called()


def test_verify_increments_attempts_on_wrong_otp(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(otp="999999")
    mock_cache.ttl.return_value = 180

    with pytest.raises(InvalidOTPError):
        verify_registration_otp(_make_input(otp="000000"))

    set_call = mock_cache.set.call_args
    updated = set_call.args[1]
    assert updated["attempts"] == 1
    assert set_call.kwargs["timeout"] == 180
    mock_create_user.assert_not_called()


def test_verify_raises_attempts_exceeded_on_fifth_failure(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(otp="999999", attempts=4)
    mock_cache.ttl.return_value = 60

    with pytest.raises(OTPAttemptsExceededError):
        verify_registration_otp(_make_input(otp="000000"))

    deleted = [c.args[0] for c in mock_cache.delete.call_args_list]
    assert build_registration_key(EMAIL) in deleted
    mock_create_user.assert_not_called()


def test_verify_raises_attempts_exceeded_when_already_at_limit(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(attempts=OTP_MAX_ATTEMPTS)

    with pytest.raises(OTPAttemptsExceededError):
        verify_registration_otp(_make_input())

    deleted = [c.args[0] for c in mock_cache.delete.call_args_list]
    assert build_registration_key(EMAIL) in deleted
    mock_create_user.assert_not_called()


def test_verify_raises_when_ttl_expired_mid_attempt(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(otp="999999")
    mock_cache.ttl.return_value = 0

    with pytest.raises(PendingRegistrationNotFoundError):
        verify_registration_otp(_make_input(otp="000000"))

    mock_create_user.assert_not_called()


# ---------------------------------------------------------------------------
# Redis-level failures
# ---------------------------------------------------------------------------


def test_verify_wraps_redis_error(
    mock_cache: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    fake_redis = MagicMock()
    fake_redis.lock.side_effect = RedisError("down")
    with patch(f"{MODULE}.get_redis_connection", return_value=fake_redis):
        with pytest.raises(ApplicationError) as exc_info:
            verify_registration_otp(_make_input())

    assert "temporarily unavailable" in exc_info.value.message
    mock_create_user.assert_not_called()


def test_verify_propagates_lock_error(
    mock_cache: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    fake_lock = _FakeLock(acquire_exc=LockError("contended"))
    fake_redis = MagicMock()
    fake_redis.lock.return_value = fake_lock
    with patch(f"{MODULE}.get_redis_connection", return_value=fake_redis):
        with pytest.raises(LockError):
            verify_registration_otp(_make_input())

    mock_create_user.assert_not_called()


def test_verify_propagates_application_error_without_rewrapping(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = None  # triggers PendingRegistrationNotFoundError

    with pytest.raises(PendingRegistrationNotFoundError):
        verify_registration_otp(_make_input())


# ---------------------------------------------------------------------------
# Security: constant-time comparisons must be used
# ---------------------------------------------------------------------------


def test_verify_uses_hmac_compare_digest_for_otp(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration()
    real_compare = __import__("hmac").compare_digest
    with patch(f"{MODULE}.hmac.compare_digest", side_effect=real_compare) as compare:
        verify_registration_otp(_make_input())

    # Called at least once for email, once for OTP.
    assert compare.call_count >= 2


def test_verify_does_not_create_user_on_wrong_otp(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(otp="999999")

    with pytest.raises(InvalidOTPError):
        verify_registration_otp(_make_input(otp="000000"))

    mock_create_user.assert_not_called()
    mock_tokens.assert_not_called()


def test_verify_does_not_delete_registration_on_non_final_wrong_otp(
    mock_cache: MagicMock,
    mock_redis: MagicMock,
    mock_create_user: MagicMock,
    mock_tokens: MagicMock,
) -> None:
    mock_cache.get.return_value = _pending_registration(otp="999999", attempts=0)
    mock_cache.ttl.return_value = 200

    with pytest.raises(InvalidOTPError):
        verify_registration_otp(_make_input(otp="000000"))

    mock_cache.delete.assert_not_called()