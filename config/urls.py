"""Main URL configuration for the project."""

from django.urls import include, path

urlpatterns = [
    path("", include("app.apis.urls")),
]