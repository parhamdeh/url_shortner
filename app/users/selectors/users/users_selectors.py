
from app.users.models import User


def get_one_user_by_email(*, email: str) -> User:
    user = User.objects.filter(email=email)
    return user

def get_one_user_by_username(*, username: str) -> User:
    user = User.objects.filter(username=username)
    return user