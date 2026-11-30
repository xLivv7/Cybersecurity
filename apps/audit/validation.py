"""Small typed allowlists, shared by the recorder and direct model insertion."""

import json
import unicodedata
from datetime import UTC, datetime

from django.core.exceptions import ValidationError

from .catalog import Action, Operation, Resource, Result

POLICY_FIELDS = {
    "levenshtein_enabled": bool,
    "password_max_age_days": int,
    "idle_timeout_minutes": int,
    "login_failure_limit": int,
    "ip_limit_enabled": bool,
    "ip_failure_limit": int,
}
ROLES = {"ADMIN", "MANAGER", "EDITOR", "EMPLOYEE", "READER"}


def invalid_payload():
    return ValidationError("Nieprawidłowe dane audytu.", code="audit_invalid")


def clean_label(value):
    if not isinstance(value, str):
        raise invalid_payload()
    return "".join(
        char
        for char in value
        if not unicodedata.category(char).startswith("C") and char not in "\u2028\u2029"
    )[:150]


def _integer(value):
    return type(value) is int and 0 <= value <= 2**63 - 1


def _date(value):
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat() == value
    except ValueError:
        return False


def _moment(value):
    if not isinstance(value, str) or len(value) > 32:
        return False
    try:
        moment = datetime.fromisoformat(value)
        return moment.tzinfo is not None and moment.utcoffset() == UTC.utcoffset(None)
    except ValueError:
        return False


def _changes(value):
    if not isinstance(value, dict) or not value.keys() <= POLICY_FIELDS.keys():
        return False
    for name, pair in value.items():
        if not isinstance(pair, dict) or pair.keys() != {"before", "after"}:
            return False
        expected = POLICY_FIELDS[name]
        if any(type(item) is not expected for item in pair.values()):
            return False
        if expected is int and any(not _integer(item) for item in pair.values()):
            return False
    return True


SNAPSHOT_FIELDS = {
    "event_filter": lambda value: _integer(value) and value > 0,
    "snapshot_id": _integer,
    "count": _integer,
    "from_date": _date,
    "through_date": _date,
    "actor_filter": _integer,
    "target_filter": _integer,
    "action_filter": lambda value: value in Action.values,
    "result_filter": lambda value: value in Result.values,
}
METADATA_FIELDS = {
    Action.ACCESS_DENIED: {
        "resource": lambda value: value in Resource.values,
        "operation": lambda value: value in Operation.values,
        "resource_id": lambda value: _integer(value) and value > 0,
    },
    Action.SETTINGS_CHANGED: {"changes": _changes},
    Action.ROLE_CHANGED: {
        "previous_role": lambda value: value in ROLES,
        "new_role": lambda value: value in ROLES,
    },
    Action.ACCOUNT_EDITED: {
        "fields": lambda value: (
            isinstance(value, list)
            and len(value) <= 3
            and all(
                type(item) is str and item in {"first_name", "last_name", "role"}
                for item in value
            )
        ),
    },
    Action.JOURNAL_VIEWED: SNAPSHOT_FIELDS,
    Action.JOURNAL_EXPORTED: SNAPSHOT_FIELDS,
    Action.INTEGRITY_CHECKED: {
        "snapshot_id": _integer,
        "count": _integer,
        "day": _date,
        "status": lambda value: value in {"intact", "tampered", "unconfirmed"},
    },
    Action.ALERT: {
        "rule": lambda value: value in {"login_failures", "password_failures"},
        "count": _integer,
        "window_seconds": lambda value: type(value) is int and value in {300, 600},
        "first_at": _moment,
        "last_at": _moment,
        "source_event_id": _integer,
    },
}


def validate_metadata(action, metadata):
    if type(metadata) is not dict or action not in Action.values:
        raise invalid_payload()
    schema = METADATA_FIELDS.get(action, {})
    if not metadata.keys() <= schema.keys():
        raise invalid_payload()
    try:
        if any(not schema[key](value) for key, value in metadata.items()):
            raise invalid_payload()
        if len(json.dumps(metadata, ensure_ascii=False).encode("utf-8")) > 4096:
            raise invalid_payload()
    except (TypeError, ValueError, OverflowError):
        raise invalid_payload() from None


def validate_labels(event):
    if any(
        clean_label(label) != label for label in (event.actor_label, event.target_label)
    ):
        raise invalid_payload()
