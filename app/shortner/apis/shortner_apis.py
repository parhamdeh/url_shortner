"""ShortURL API views.

Both views inherit directly from rest_framework.views.APIView.
No generics, no mixins. Each HTTP method is implemented explicitly and
delegates all write logic to the service layer and all read logic to
the selector layer.
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from app.apis.renderer import CustomResponseRenderer
from app.shortner.apis.shortner_serializers import (
    ShortURLInputSerializer,
    ShortURLOutputSerializer,
)
from app.shortner.exceptions.short_url_exceptions import ShortURLNotFoundError
from app.shortner.selectors.short_url_selectors import (
    get_user_short_url_by_code,
    get_user_short_urls,
)
from app.shortner.services.short_url_services import (
    create_short_url,
    delete_short_url,
    update_short_url,
)


class ShortURLListCreateApi(APIView):
    """List and create short URLs for the authenticated user."""

    permission_classes = (IsAuthenticated,)
    renderer_classes = (CustomResponseRenderer,)

    def get(self, request: Request) -> Response:
        """Return all short URLs owned by the authenticated user."""
        queryset = get_user_short_urls(user=request.user)
        serializer = ShortURLOutputSerializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request: Request) -> Response:
        """Create a new short URL for the authenticated user."""
        serializer = ShortURLInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        url = create_short_url(
            user=request.user,
            original_url=serializer.validated_data["original_url"],
            short_code=serializer.validated_data.get("short_code"),
            expires_at=serializer.validated_data.get("expires_at"),
            is_active=serializer.validated_data.get("is_active", True),
        )

        return Response(
            ShortURLOutputSerializer(url).data,
            status=status.HTTP_201_CREATED,
        )


