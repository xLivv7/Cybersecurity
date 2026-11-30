"""Bounded CSV for human inspection; no disk copies or executable formula cells."""

import csv
import unicodedata
from datetime import UTC
from io import StringIO

from django.core.exceptions import ValidationError

from .presentation import metadata_text

EXPORT_LIMIT = 10_000
COLUMNS = (
    "ID",
    "Czas UTC",
    "Akcja",
    "Opis",
    "Wynik",
    "Powód",
    "Typ wykonawcy",
    "ID wykonawcy",
    "Wykonawca",
    "ID konta docelowego",
    "Konto docelowe",
    "IP",
    "Status IP",
    "Kontekst",
    "Klucz korelacji",
    "Metadane",
)


class ExportLimitExceeded(ValidationError):
    def __init__(self):
        super().__init__(
            "Eksport obejmuje więcej niż 10 000 wpisów. Zawęź filtry i spróbuj ponownie.",
            code="export_limit",
        )


def text_cell(value):
    if value is None:
        return ""
    text = "".join(
        " "
        if unicodedata.category(char).startswith("C") or char in "\u2028\u2029"
        else char
        for char in str(value)
    )
    probe = unicodedata.normalize("NFKC", text).lstrip()
    while probe.startswith(("'", '"')):
        probe = probe[1:].lstrip()
    # A visible literal prefix survives import/re-save without relying on a
    # spreadsheet's interpretation of leading apostrophes or control characters.
    return "Tekst: " + text if probe.startswith(("=", "+", "-", "@")) else text


def csv_content(records):
    buffer = StringIO(newline="")
    writer = csv.writer(
        buffer, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n"
    )
    writer.writerow(COLUMNS)
    count = 0
    for event in records:
        count += 1
        if count > EXPORT_LIMIT:
            raise ExportLimitExceeded()
        values = (
            event.pk,
            event.occurred_at.astimezone(UTC)
            .isoformat(timespec="microseconds")
            .replace("+00:00", "Z"),
            event.action,
            event.description,
            event.result,
            event.reason,
            event.actor_kind,
            event.actor_id,
            event.actor_label,
            event.target_id,
            event.target_label,
            event.ip_address,
            event.ip_status,
            event.scope,
            event.identity_key,
            metadata_text(event),
        )
        writer.writerow([text_cell(value) for value in values])
    return buffer.getvalue().encode("utf-8-sig")
