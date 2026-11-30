"""Independent byte vectors and sensitivity of all immutable audit fields."""

import hashlib
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.audit.integrity import (
    FIELDS,
    canonical_record,
    daily_manifest,
    day_filename,
    framed_record,
)
from apps.audit.models import AuditEvent


def example():
    return AuditEvent(
        id=7,
        occurred_at=datetime(
            2026, 1, 2, 1, 0, 0, 123456, tzinfo=timezone(timedelta(hours=1))
        ),
        action="role_changed",
        result="success",
        reason="accepted",
        actor_kind="system",
        actor_id=None,
        actor_label="operator Ł",
        target_id=3,
        target_label="Żółć",
        identity_key="",
        ip_address=None,
        ip_status="local",
        scope="",
        metadata={"new_role": "READER"},
    )


def test_independent_exact_utf8_vector_and_digest():
    expected = '{"action":"role_changed","actor_id":null,"actor_kind":"system","actor_label":"operator Ł","id":7,"identity_key":"","ip_address":null,"ip_status":"local","metadata":{"new_role":"READER"},"occurred_at":"2026-01-02T00:00:00.123456Z","reason":"accepted","result":"success","scope":"","target_id":3,"target_label":"Żółć"}'.encode(
        "utf-8"
    )
    assert canonical_record(example()) == expected
    assert framed_record(example()) == len(expected).to_bytes(8, "big") + expected
    # Literal expected bytes, independent of the serializer's field iteration.
    stream = (
        b"AUDIT-DAY-V1\x002026-01-02\x00" + len(expected).to_bytes(8, "big") + expected
    )
    assert (
        hashlib.sha256(stream).hexdigest()
        == "1871b81595f60ecaa2259c11653d7b33b321ebe1fd1ee502ddc342205dc2c294"
    )


@pytest.mark.parametrize("field", FIELDS)
def test_every_immutable_field_changes_digest(field):
    event = example()
    before = hashlib.sha256(framed_record(event)).digest()
    value = getattr(event, field)
    setattr(
        event,
        field,
        {"extra": True}
        if field == "metadata"
        else event.occurred_at + timedelta(microseconds=1)
        if field == "occurred_at"
        else value + 1
        if type(value) is int
        else 1
        if value is None and field.endswith("_id")
        else "changed",
    )
    assert hashlib.sha256(framed_record(event)).digest() != before


def test_field_contract_covers_model_and_metadata_order_is_stable():
    assert set(FIELDS) == {field.attname for field in AuditEvent._meta.concrete_fields}
    event = example()
    event.metadata = {"z": 1, "a": {"y": None, "x": ["Ł", True]}}
    other = deepcopy(event)
    other.metadata = {"a": {"x": ["Ł", True], "y": None}, "z": 1}
    assert canonical_record(event) == canonical_record(other)
    event.occurred_at = event.occurred_at.replace(tzinfo=None)
    with pytest.raises(ValueError):
        canonical_record(event)


@pytest.mark.django_db
def test_days_utc_id_order_null_unicode_and_missing_whole_day(clock):
    from apps.audit.catalog import Action, Reason, Result
    from apps.audit.recorder import operator_context, record_event

    events = []
    for moment in [
        datetime(2026, 1, 2, tzinfo=UTC),
        datetime(2026, 1, 1, 23, 59, 59, 999999, tzinfo=UTC),
        datetime(2026, 1, 3, tzinfo=UTC),
    ]:
        clock.set(moment)
        events.append(
            record_event(
                operator_context(),
                Action.ADMIN_RECOVERED,
                Result.FAILURE,
                Reason.CONFLICT,
            )
        )
    manifest = daily_manifest()
    assert set(manifest["days"]) >= {"2026-01-01", "2026-01-02", "2026-01-03"}
    assert manifest["snapshot_id"] == events[-1].pk
    prefix = daily_manifest(upper_id=events[1].pk)
    assert "2026-01-03" not in prefix["days"]
    for day, item in manifest["days"].items():
        start = datetime.fromisoformat(day).replace(tzinfo=UTC)
        records = list(
            AuditEvent.objects.filter(
                occurred_at__gte=start, occurred_at__lt=start + timedelta(days=1)
            ).order_by("id")
        )
        digest = hashlib.sha256(b"AUDIT-DAY-V1\x00" + day.encode("ascii") + b"\x00")
        for record in records:
            raw = json.loads(canonical_record(record))
            assert raw["occurred_at"].endswith("Z")
            digest.update(framed_record(record))
        assert item["sha256"] == digest.hexdigest()
        assert item["count"] == len(records)
        assert item["last_id"] == records[-1].pk


def test_day_filename_rejects_paths():
    assert day_filename("2026-01-02") == "2026-01-02.sha256.json"
    for value in ["../x", "2026-1-2", "2026-02-30"]:
        with pytest.raises(ValueError):
            day_filename(value)
