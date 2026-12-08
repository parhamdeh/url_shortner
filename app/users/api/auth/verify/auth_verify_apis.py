class VerifyRegistrationApi(APIView):
    """Verify a signup OTP and return authentication tokens."""

    permission_classes = (AllowAny,)
    throttle_classes = (OTPRequestThrottle,)

    @extend_schema(
        tags=["auth"],
        request=OTPVerifySerializer,
        responses={200: AuthTokenResponseSerializer},
        auth=[],
        description="Consume a single-use signup OTP and issue access/refresh tokens.",
    )
    def post(self, request: Request) -> Response:
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = verify_registration(**serializer.validated_data)
        payload = {
            "access": result["access"],
            "refresh": result["refresh"],
            "user": UserPublicSerializer(result["user"]).data,
        }
        return Response(payload, status=status.HTTP_200_OK)
