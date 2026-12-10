
"""Serializers for user logout."""

from rest_framework import serializers


class AuthLogoutInputSerializer(serializers.Serializer):
    """Validate the refresh token submitted for logout."""

    refresh_token = serializers.CharField(
        write_only=True,
        required=True,
        trim_whitespace=True,
    )
