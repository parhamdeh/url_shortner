
"""Login API endpoint."""

from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema

from app.users.api.auth.login.auth_login_serializers import (
    AuthLoginInputSerializer,
    AuthTokenResponseSerializer,
)
from app.users.services.auth.login_services import login_user
from app.utils.types.auth_types import AuthLoginTypes


class LoginApi(APIView):
    """Authenticate users using email and password."""

    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    @extend_schema(
        tags=["Authentication"],
        summary="User login",
        description="Authenticate a user using email and password.",
        request=AuthLoginInputSerializer,
        responses={
            status.HTTP_200_OK: AuthTokenResponseSerializer,
        },
    )
    def post(self, request: Request) -> Response:
        """Validate login credentials and authenticate the user."""
        serializer = AuthLoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        input_data = AuthLoginTypes(
            email=serializer.validated_data["email"].strip().lower(),
            password=serializer.validated_data["password"],
        )

        tokens = login_user(
            data=input_data
        )

        return Response(
            data=AuthTokenResponseSerializer(tokens).data,
            status=status.HTTP_200_OK,
        )
