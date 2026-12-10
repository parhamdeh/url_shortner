# tests/unit/users/services/auth/test_login_services.py
"""Unit tests for login_user service.

Synchronous. login_user is a plain sync function that calls Django's
authenticate() and _generate_auth_tokens(). No async API is involved.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.users.exceptions.auth_exceptions import InvalidCredentialsError
from app.users.services.auth.login_services import login_user
from app.utils.types.auth_types import AuthLoginTypes, AuthTokenResultType

pytestmark = pytest.mark.unit

MODULE = "app.users.services.auth.login_services"

EMAIL = "user@example.com"
PASSWORD = "Strong-Pass-123!"
USER_ID = 42


def _make_input(*, email: str = EMAIL, password: str = PASSWORD) -> AuthLoginTypes:
    return AuthLoginTypes(email=email, password=password)


@pytest.fixture()
def mock_authenticate() -> MagicMock:
    """Mock Django's authenticate at the module-local import location."""
    user = MagicMock(name="User")
    user.id = USER_ID
    fake = MagicMock(return_value=user, name="authenticate")
    with patch(f"{MODULE}.authenticate", fake):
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


def test_login_returns_auth_token_result_on_valid_credentials(
    mock_authenticate: MagicMock, mock_tokens: MagicMock
) -> None:
    result = login_user(data=_make_input())

    assert isinstance(result, AuthTokenResultType)
    assert result.access_token == "access-token"
    assert result.refresh_token == "refresh-token"
    assert result.user is mock_authenticate.return_value


def test_login_returns_user_instance_in_result(
    mock_authenticate: MagicMock, mock_tokens: MagicMock
) -> None:
    result = login_user(data=_make_input())
    assert result.user is mock_authenticate.return_value
    assert result.user.id == USER_ID


def test_login_passes_original_password_to_authenticate(
    mock_authenticate: MagicMock, mock_tokens: MagicMock
) -> None:
    login_user(data=_make_input(password="  Pass with spaces  "))

    call = mock_authenticate.call_args
    assert call.kwargs["password"] == "  Pass with spaces  "


# ---------------------------------------------------------------------------
# Email normalization
# ---------------------------------------------------------------------------


def test_login_normalizes_email_before_authenticate(
    mock_authenticate: MagicMock, mock_tokens: MagicMock
) -> None:
    login_user(data=_make_input(email="USER@EXAMPLE.COM"))

    call = mock_authenticate.call_args
    assert call.kwargs["email"] == "user@example.com"


def test_login_strips_email_whitespace(
    mock_authenticate: MagicMock, mock_tokens: MagicMock
) -> None:
    login_user(data=_make_input(email="  user@example.com  "))

    call = mock_authenticate.call_args
    assert call.kwargs["email"] == "user@example.com"


# ---------------------------------------------------------------------------
# Failure
# ---------------------------------------------------------------------------


def test_login_raises_invalid_credentials_when_authenticate_returns_none(
    mock_tokens: MagicMock,
) -> None:
    with patch(f"{MODULE}.authenticate", return_value=None):
        with pytest.raises(InvalidCredentialsError) as exc_info:
            login_user(data=_make_input())

    assert exc_info.value.message == "Invalid credentials."
    mock_tokens.assert_not_called()


def test_login_does_not_generate_tokens_on_failure(
    mock_tokens: MagicMock,
) -> None:
    with patch(f"{MODULE}.authenticate", return_value=None):
        with pytest.raises(InvalidCredentialsError):
            login_user(data=_make_input())

    mock_tokens.assert_not_called()


def test_login_propagates_authenticate_exception() -> None:
    with patch(
        f"{MODULE}.authenticate", side_effect=RuntimeError("backend down")
    ):
        with pytest.raises(RuntimeError, match="backend down"):
            login_user(data=_make_input())


def test_login_error_message_does_not_leak_which_field_is_wrong(
    mock_tokens: MagicMock,
) -> None:
    """The error message must be identical for unknown-email and wrong-password."""
    # Case 1: authenticate returns None (simulates either failure).
    with patch(f"{MODULE}.authenticate", return_value=None):
        with pytest.raises(InvalidCredentialsError) as exc_unknown:
            login_user(data=_make_input(email="nobody@example.com"))

    with patch(f"{MODULE}.authenticate", return_value=None):
        with pytest.raises(InvalidCredentialsError) as exc_wrong_pw:
            login_user(data=_make_input(password="WrongPass!"))

    # The messages must be identical — no user enumeration.
    assert exc_unknown.value.message == exc_wrong_pw.value.message
    assert "email" not in exc_unknown.value.message.lower()
    assert "password" not in exc_unknown.value.message.lower()