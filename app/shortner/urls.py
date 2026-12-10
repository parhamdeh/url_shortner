"""ShortURL URL configuration."""
from django.urls import path

from app.shortner.apis.shortner_apis import (
    ShortURLListCreateApi,
)
from app.shortner.apis.shortner_id.shortner_id_apis import (
    ShortURLRetrieveUpdateDestroyApi,
)

app_name = "short_urls"

urlpatterns = [
    path(
        "",
        ShortURLListCreateApi.as_view(),
        name="list-create",
    ),
    path(
        "<str:short_code>/",
        ShortURLRetrieveUpdateDestroyApi.as_view(),
        name="detail",
    ),
]