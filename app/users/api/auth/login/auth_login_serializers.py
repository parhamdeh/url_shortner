
"""Serializers for user login."""

from rest_framework import serializers


class AuthLoginInputSerializer(serializers.Serializer):
    """Validate email and password for user authentication."""

    email = serializers.EmailField(
        max_length=254,
        trim_whitespace=True,
        required=True,
    )

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
        required=True,
        max_length=128,
        style={"input_type": "password"},
    )


class AuthTokenResponseSerializer(serializers.Serializer):
    """Represent authentication tokens returned after successful login."""

    access_token = serializers.CharField(read_only=True)
    refresh_token = serializers.CharField(read_only=True)
