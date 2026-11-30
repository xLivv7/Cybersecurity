"""Allowlisted metadata is plain text, escaped by HTML and CSV renderers."""

import json

from django.core.exceptions import ValidationError

from .validation import validate_metadata


def metadata_text(event):
    try:
        validate_metadata(event.action, event.metadata)
    except ValidationError:
        return "Nieprawidłowe metadane"
    return (
        json.dumps(event.metadata, ensure_ascii=False, sort_keys=True, indent=2)
        if event.metadata
        else ""
    )
