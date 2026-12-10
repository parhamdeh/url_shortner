"""User application URL configuration."""

from django.urls import include, path

from app.users.urls.auth_urls import app_name as auth_app_name
from app.users.urls.auth_urls import urlpatterns as auth_urlpatterns

app_name = "users"

urlpatterns = [
    path(
        "auth/",
        include((auth_urlpatterns, auth_app_name), namespace=auth_app_name),
    ),
]