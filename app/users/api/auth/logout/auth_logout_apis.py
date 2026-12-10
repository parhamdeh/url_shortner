
"""Logout API endpoint."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from app.users.api.auth.logout.auth_logout_serializers import (
    AuthLogoutInputSerializer,
)
from app.users.services.auth.logout_services import logout_user


class LogoutApi(APIView):
    """Blacklist the authenticated user's refresh token."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Authentication"],
        summary="User logout",
        description="Blacklist the authenticated user's refresh token.",
        request=AuthLogoutInputSerializer,
        responses={
            status.HTTP_204_NO_CONTENT: None,
        },
    )
    def post(self, request: Request) -> Response:
        """Validate the refresh token and terminate the session."""
        serializer = AuthLogoutInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        logout_user(
            user=request.user,
            refresh_token=serializer.validated_data["refresh_token"],
        )

        return Response(status=status.HTTP_204_NO_CONTENT)
