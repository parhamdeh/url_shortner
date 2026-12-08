
from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from app.apis.renderer import CustomResponseRenderer
from app.apis.throttle import PublicThrottle
from app.users.api.auth.register.auth_register_serializers import (
    PendingOtpResponseSerializer,
    SignUpSerializer,
)
from app.users.services.auth.register_services import register_user
from app.utils.types.auth_types import AuthRegisterTypes


class SignUpApi(APIView):
    """
    Register a user and initiate OTP verification.

    The user is not created in the database until OTP verification.
    """

    permission_classes = (AllowAny,)
    throttle_classes = (PublicThrottle,)
    renderer_classes = (CustomResponseRenderer,)

    @extend_schema(
        tags=["Authentication"],
        request=SignUpSerializer,
        responses={
            status.HTTP_202_ACCEPTED: PendingOtpResponseSerializer,
        },
        auth=[],
        description=(
            "Validate registration data, store a pending registration "
            "in cache, and send an OTP. The user is created only "
            "after successful OTP verification."
        ),
    )
    def post(self, request: Request) -> Response:
        """Validate registration data and initiate OTP verification."""

        serializer = SignUpSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        input_data = AuthRegisterTypes(
            **serializer.validated_data
        )

        response_data = register_user(input_data)

        return Response(
            response_data,
            status=status.HTTP_202_ACCEPTED,
        )
