
"""Short URL database model."""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from app.utils.models import BaseModel


short_code_validator = RegexValidator(
    regex=r"^[a-z0-9](?:[a-z0-9_-]{0,30}[a-z0-9])?$",
    message=_(
        "Short code must contain lowercase letters, numbers, "
        "hyphens, or underscores."
    ),
)


class ShortURL(BaseModel):
    """
    Store shortened URLs owned by registered users.

    Each short URL has a unique short code and an optional expiration date.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="short_urls",
        verbose_name=_("User"),
        help_text=_("User who owns this shortened URL."),
    )

    original_url = models.URLField(
        max_length=2048,
        verbose_name=_("Original URL"),
        help_text=_("The original destination URL."),
    )

    short_code = models.CharField(
        max_length=32,
        unique=True,
        validators=[short_code_validator],
        verbose_name=_("Short Code"),
        help_text=_("Unique code used to access the original URL."),
    )

    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Expiration Date"),
        help_text=_("Optional expiration date for this shortened URL."),
    )

    is_active = models.BooleanField(
        default=True,
        db_index=True,
        verbose_name=_("Is Active"),
        help_text=_("Whether this shortened URL is active."),
    )

    class Meta:
        verbose_name = _("Short URL")
        verbose_name_plural = _("Short URLs")
        ordering = ("-created_at",)
        indexes = [
            models.Index(
                fields=["user", "-created_at"],
                name="shorturl_user_created_idx",
            ),
            models.Index(
                fields=["expires_at"],
                name="shorturl_expires_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(expires_at__isnull=True)
                    | Q(expires_at__gt=F("created_at"))
                ),
                name="shorturl_expiry_after_creation",
            ),
        ]

    def __str__(self) -> str:
        """Return the short code as the model representation."""
        return self.short_code
