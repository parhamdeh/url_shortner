"""Authentication URL configuration."""

from django.urls import path

from app.users.api.auth.register.auth_register_apis import SignUpApi
from app.users.api.auth.verify.auth_verify_apis import VerifyRegistrationOTPApi

app_name = "auth"

urlpatterns = [
    path(
        "register/",
        SignUpApi.as_view(),
        name="register",
    ),
    path(
        "verify-registration/",
        VerifyRegistrationOTPApi.as_view(),
        name="verify-registration",
    ),
]