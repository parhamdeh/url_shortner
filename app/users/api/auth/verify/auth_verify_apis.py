"""API endpoint for registration OTP verification."""

from django.utils.translation import gettext_lazy as _

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from app.users.api.auth.verify.auth_verify_serializers import (
    VerifyRegistrationOTPSerializer,
    VerifyRegistrationOTPResponseSerializer,
)
from app.utils.types.auth_types import (
    AuthVerifyRegistrationOTPInputType,
)
from app.users.services.auth.verify_services import (
    verify_registration_otp,
)

import logging

logger = logging.getLogger(__name__)


class VerifyRegistrationOTPApi(APIView):
    """Verify registration OTP and authenticate the new user."""

    permission_classes = (AllowAny,)
    throttle_classes = (AnonRateThrottle,)

    @extend_schema(
        operation_id="verify_registration_otp",
        tags=["Authentication"],
        summary="Verify registration OTP",
        description=(
            "Verify registration OTP, create the user account "
            "and issue authentication tokens."
        ),
        request=VerifyRegistrationOTPSerializer,
        responses={
            status.HTTP_201_CREATED: VerifyRegistrationOTPResponseSerializer,
        },
        auth=[],
    )
    def post(self, request: Request) -> Response:
        """Verify OTP and return authentication credentials."""

        logger.warning("VERIFY API VIEW REACHED")

        serializer = VerifyRegistrationOTPSerializer(
            data=request.data,
        )
        serializer.is_valid(raise_exception=True)

        input_data = AuthVerifyRegistrationOTPInputType(
            **serializer.validated_data,
        )

        result = verify_registration_otp(input_data)

        response_serializer = VerifyRegistrationOTPResponseSerializer(
            instance={
                "access": result.access_token,
                "refresh": result.refresh_token,
                "user": result.user,
            }
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )