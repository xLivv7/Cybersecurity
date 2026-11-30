"""Validate mandatory runtime invariants without opening the local database."""

from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config.settings._audit import validate_directory


def validate_runtime():
    if not apps.is_installed("apps.audit"):
        raise ImproperlyConfigured("Aplikacja apps.audit jest obowiązkowa.")
    if hasattr(settings, "AUDIT_ENABLED"):
        raise ImproperlyConfigured(
            "AUDIT_ENABLED nie jest obsługiwane; audyt jest obowiązkowy."
        )
    if settings.USE_TZ is not True:
        raise ImproperlyConfigured("Audyt wymaga USE_TZ=True.")
    if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
        raise ImproperlyConfigured("Obecna ochrona dziennika wymaga SQLite.")
    if settings.DATABASE_ROUTERS:
        raise ImproperlyConfigured(
            "Audyt i operacje chronione wymagają wspólnej bazy default."
        )
    static_dirs = [
        entry[1] if isinstance(entry, (list, tuple)) else entry
        for entry in settings.STATICFILES_DIRS
    ]
    validate_directory(
        getattr(settings, "AUDIT_INTEGRITY_DIR", None),
        base_dir=settings.BASE_DIR,
        public_roots=[settings.STATIC_ROOT, settings.MEDIA_ROOT, *static_dirs],
    )
