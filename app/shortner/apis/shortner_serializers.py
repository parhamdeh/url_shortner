"""Serializers for ShortURL API."""
from __future__ import annotations

from rest_framework import serializers

from app.shortner.models import ShortURL, short_code_validator


class ShortURLInputSerializer(serializers.Serializer):
    """Validate ShortURL create/update input."""

    original_url = serializers.URLField(max_length=2048, required=True)
    short_code = serializers.CharField(
        max_length=32, required=False, validators=[short_code_validator]
    )
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, default=True)


class ShortURLOutputSerializer(serializers.ModelSerializer):
    """Serialize ShortURL output."""

    class Meta:
        model = ShortURL
        fields = (
            "id",
            "short_code",
            "original_url",
            "expires_at",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields