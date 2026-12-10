
from app.utils.exceptions.app import ApplicationError


class UserAlreadyExistsError(ApplicationError):
    """Raised when a user with the same unique information exists."""


class EmailAlreadyExistsError(UserAlreadyExistsError):
    """Raised when the email address is already registered."""


class UsernameAlreadyExistsError(UserAlreadyExistsError):
    """Raised when the username is already taken."""


class UserNotFoundError(ApplicationError):
    """Raised when the requested user does not exist."""


class UserCreationError(ApplicationError):
    """Raised when user creation fails."""


class UserInactiveError(ApplicationError):
    """Raised when an inactive user attempts a restricted operation."""


class InvalidCredentialsError(ApplicationError):
    """Raised when authentication credentials are invalid."""


class AuthenticationFailedError(ApplicationError):
    """Raised when the authentication process fails unexpectedly."""
