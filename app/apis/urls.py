"""Main API URL configuration."""

from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

app_name = "api"

urlpatterns = [
    path(
        "api/schema/",
        SpectacularAPIView.as_view(),
        name="schema",
    ),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(
            url="/api/schema/",
        ),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(
            url="/api/schema/",
        ),
        name="redoc",
    ),
    path(
        "api/users/",
        include("app.users.urls", 
        namespace="users"),
    ),
    path(
    "api/urls/",
    include("app.urls.urls", 
    namespace="urls"
        ),
    ),
]