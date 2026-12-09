from app.users.models import User
from app.users.exceptions.auth_exceptions import EmailAlreadyExistsError, UsernameAlreadyExistsError
from app.users.services.auth.utils_services import normalize_email
from app.users.selectors.users.users_selectors import get_one_user_by_username, get_one_user_by_email
from app.utils.exceptions.app import ApplicationError

from django.db import IntegrityError, transaction
from django.utils.translation import gettext_lazy as _

from typing import Any



def _create_user(
    registration_data: dict[str, Any],
) -> Any:
    """
    Create a user using validated pending registration data.

    The password is already hashed before being stored in cache.

    Args:
        registration_data: Pending registration information.

    Returns:
        Newly created user instance.

    Raises:
        EmailAlreadyExistsError: If email is already registered.
        UsernameAlreadyExistsError: If username is already registered.
        ApplicationError: If database integrity fails.
    """
    email = normalize_email(str(registration_data["email"]))
    username = str(registration_data["username"]).strip()

    if get_one_user_by_email(email=email).exists():
        raise EmailAlreadyExistsError(
            str(_("This email address is already registered."))
        )

    if get_one_user_by_username(username=username).exists():
        raise UsernameAlreadyExistsError(
            str(_("This username is already taken."))
        )

    try:
        return User.objects.create(
            email=email,
            username=username,
            last_name=registration_data["last_name"],
            password=registration_data["password"],
            birth_date=registration_data.get("birth_date"),
        )

    except IntegrityError as exc:
        raise ApplicationError(
            str(_("Could not create the user account."))
        ) from exc