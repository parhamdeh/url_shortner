"""Authentication URL configuration."""

from django.urls import path

from app.users.api.auth.register.auth_register_apis import SignUpApi
from app.users.api.auth.verify.auth_verify_apis import VerifyRegistrationOTPApi
from app.users.api.auth.logout.auth_logout_apis import LogoutApi
from app.users.api.auth.login.auth_login_apis import LoginApi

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
    path(
        "login/", 
        LoginApi.as_view(), 
        name="login"
    ),
    path(
        "logout/",
        LogoutApi.as_view(), 
        name="logout"
    ),
]
