
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from app.users.models import User


class SignUpSerializer(serializers.Serializer):
    """Validate public user registration data."""

    email = serializers.EmailField(
        required=True,
        max_length=254,
    )

    username = serializers.CharField(
        required=True,
        max_length=150,
        trim_whitespace=True,
    )

    last_name = serializers.CharField(
        required=True,
        max_length=150,
        trim_whitespace=True,
    )

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
    )

    confirm_password = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
    )

    birth_date = serializers.DateField(
        required=False,
        allow_null=True,
    )

    def validate_email(self, value: str) -> str:
        """Normalize email and check uniqueness."""

        normalized_email = value.strip().lower()

        if User.objects.filter(email__iexact=normalized_email).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )

        return normalized_email

    def validate_username(self, value: str) -> str:
        """Normalize username and check uniqueness."""

        normalized_username = value.strip()

        if User.objects.filter(username__iexact=normalized_username).exists():
            raise serializers.ValidationError(
                "This username is already taken."
            )

        return normalized_username

    def validate(self, attrs: dict) -> dict:
        """Validate password confirmation and password strength."""

        password = attrs["password"]
        confirm_password = attrs.pop("confirm_password")

        if password != confirm_password:
            raise serializers.ValidationError({
                "confirm_password": "Passwords do not match."
            })

        validate_password(password)

        return attrs

class PendingOtpResponseSerializer(serializers.Serializer):
    ...