from rest_framework import serializers



class ShortURLUpdateSerializer(serializers.Serializer):
    """Validate ShortURL update input (all fields optional)."""

    original_url = serializers.URLField(max_length=2048, required=False)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False)