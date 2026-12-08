"""User application URL configuration."""

from django.urls import include, path

from app.users.urls.auth_urls import urlpatterns as auth_urlpatterns

urlpatterns = [
    path("auth/", include(auth_urlpatterns)),
]