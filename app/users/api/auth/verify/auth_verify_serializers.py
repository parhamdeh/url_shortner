"""Authentication request and response serializers."""

from rest_framework import serializers


class VerifyRegistrationOTPSerializer(serializers.Serializer):
    """Validate registration OTP verification requests."""

    email = serializers.EmailField(max_length=254)

    otp = serializers.CharField(
        min_length=6,
        max_length=6,
        trim_whitespace=True,
        write_only=True,
    )

    def validate_email(self, value: str) -> str:
        """Normalize email address."""
        return value.strip().lower()

    def validate_otp(self, value: str) -> str:
        """Validate six-digit OTP format."""
        if not value.isascii() or not value.isdigit():
            raise serializers.ValidationError(
                "OTP must contain exactly six digits."
            )

        return value


class VerifiedUserSerializer(serializers.Serializer):
    """Serialize authenticated user information."""

    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    username = serializers.CharField(read_only=True)
    last_name = serializers.CharField(read_only=True)
    birth_date = serializers.DateField(read_only=True)


class VerifyRegistrationOTPResponseSerializer(serializers.Serializer):
    """Serialize successful OTP verification response data."""

    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)
    user = VerifiedUserSerializer(read_only=True)