"""Versioned UTC audit bytes and daily SHA-256; no implicit trust bootstrap."""

import hashlib
import json
from datetime import UTC

from .models import AuditEvent

VERSION = 1
FIELDS = (
    "id",
    "occurred_at",
    "action",
    "result",
    "reason",
    "actor_kind",
    "actor_id",
    "actor_label",
    "target_id",
    "target_label",
    "identity_key",
    "ip_address",
    "ip_status",
    "scope",
    "metadata",
)


def json_bytes(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_record(event):
    values = {field: getattr(event, field) for field in FIELDS}
    if event.occurred_at.tzinfo is None:
        raise ValueError("Audit time must be timezone aware")
    values["occurred_at"] = (
        event.occurred_at.astimezone(UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )
    return json_bytes(values)


def framed_record(event):
    payload = canonical_record(event)
    return len(payload).to_bytes(8, "big") + payload


def daily_manifest(*, upper_id=None, excluded_ids=()):
    records = AuditEvent.objects.all()
    if upper_id is not None:
        records = records.filter(pk__lte=upper_id)
    if excluded_ids:
        records = records.exclude(pk__in=excluded_ids)
    days = {}
    digests = {}
    count = last = 0
    for event in records.order_by("id").iterator(chunk_size=500):
        day = event.occurred_at.astimezone(UTC).date().isoformat()
        if day not in days:
            days[day] = {"version": VERSION, "day": day, "count": 0, "last_id": 0}
            digests[day] = hashlib.sha256(
                b"AUDIT-DAY-V1\x00" + day.encode("ascii") + b"\x00"
            )
        digests[day].update(framed_record(event))
        days[day]["count"] += 1
        days[day]["last_id"] = event.pk
        count += 1
        last = event.pk
    for day, digest in digests.items():
        days[day]["sha256"] = digest.hexdigest()
    return {"version": VERSION, "snapshot_id": last, "count": count, "days": days}


def day_filename(day):
    from datetime import date

    if not isinstance(day, str) or date.fromisoformat(day).isoformat() != day:
        raise ValueError("Invalid UTC day")
    return f"{day}.sha256.json"
