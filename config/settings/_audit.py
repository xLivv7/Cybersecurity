"""Audit storage has no off switch and is never configured by HTTP input."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def directory_from_environment(base_dir, *, production=False):
    if "AUDIT_ENABLED" in os.environ:
        raise ImproperlyConfigured(
            "AUDIT_ENABLED nie jest obsługiwane; audyt jest obowiązkowy."
        )
    value = os.environ.get("AUDIT_INTEGRITY_DIR", "").strip()
    if production and not value:
        raise ImproperlyConfigured(
            "Ustaw bezwzględny AUDIT_INTEGRITY_DIR poza katalogami publicznymi."
        )
    directory = Path(value) if value else base_dir / ".runtime" / "audit-integrity"
    if not directory.is_absolute():
        raise ImproperlyConfigured("AUDIT_INTEGRITY_DIR musi być ścieżką bezwzględną.")
    return directory


def validate_directory(directory, *, base_dir, public_roots):
    try:
        if not isinstance(directory, (str, Path)) or not str(directory).strip():
            raise ValueError
        candidate = Path(directory)
        if not candidate.is_absolute() or any(
            ord(char) < 32 for char in str(candidate)
        ):
            raise ValueError
        candidate = candidate.resolve()
        root = Path(base_dir).resolve()
        if candidate == Path(candidate.anchor):
            raise ValueError
        if candidate.is_relative_to(root) and not candidate.is_relative_to(
            root / ".runtime"
        ):
            raise ValueError
        for public in public_roots:
            if public:
                public = Path(public).resolve()
                if candidate.is_relative_to(public) or public.is_relative_to(candidate):
                    raise ValueError
        nearest = next(
            (parent for parent in [candidate, *candidate.parents] if parent.exists()),
            None,
        )
        if nearest is None or not nearest.is_dir():
            raise ValueError
        return candidate
    except (ValueError, TypeError, OSError, RuntimeError):
        raise ImproperlyConfigured(
            "AUDIT_INTEGRITY_DIR wymaga prywatnego katalogu poza katalogami publicznymi; "
            "wewnątrz projektu dozwolone jest wyłącznie .runtime."
        ) from None
