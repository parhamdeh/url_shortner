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
    ShortURLOutputSerializer,
)
from app.shortner.apis.shortner_id.shortner_id_serializers import ShortURLUpdateSerializer
from app.shortner.exceptions.short_url_exceptions import ShortURLNotFoundError
from app.shortner.selectors.short_url_selectors import (
    get_user_short_url_by_code,
)
from app.shortner.services.short_url_services import (
    delete_short_url,
    update_short_url,
)



class ShortURLRetrieveUpdateDestroyApi(APIView):
    """Retrieve, update, or delete a short URL owned by the user."""

    permission_classes = (IsAuthenticated,)
    renderer_classes = (CustomResponseRenderer,)

    def _get_owned_url(self, *, user, short_code: str):
        """Resolve the URL or raise ShortURLNotFoundError (404).

        Ownership is enforced here: a user can only reach URLs they own.
        """
        url = get_user_short_url_by_code(user=user, short_code=short_code)
        if url is None:
            raise ShortURLNotFoundError(message="Short URL not found.")
        return url

    def get(self, request: Request, short_code: str) -> Response:
        """Return a single short URL owned by the authenticated user."""
        url = self._get_owned_url(user=request.user, short_code=short_code)
        return Response(ShortURLOutputSerializer(url).data)

    def put(self, request: Request, short_code: str) -> Response:
        """Full update of a short URL owned by the authenticated user."""
        return self._update(request=request, short_code=short_code)

    def patch(self, request: Request, short_code: str) -> Response:
        """Partial update of a short URL owned by the authenticated user."""
        return self._update(request=request, short_code=short_code)

    def _update(self, *, request: Request, short_code: str) -> Response:
        serializer = ShortURLUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        url = update_short_url(
            user=request.user,
            short_code=short_code,
            original_url=serializer.validated_data.get("original_url"),
            expires_at=serializer.validated_data.get("expires_at"),
            is_active=serializer.validated_data.get("is_active"),
        )
        return Response(ShortURLOutputSerializer(url).data)

    def delete(self, request: Request, short_code: str) -> Response:
        """Delete a short URL owned by the authenticated user."""
        delete_short_url(user=request.user, short_code=short_code)
        return Response(status=status.HTTP_204_NO_CONTENT)