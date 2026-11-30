"""Explicit deployment checks and write-time protection against missing guards."""

import re
from importlib import import_module

from django.db import DatabaseError


def _normalized(sql):
    return re.sub(r"\s+", " ", sql).strip().rstrip(";")


def ensure_schema(connection):
    # The migration is the frozen definition of the installed SQL protection.
    protection = import_module("apps.audit.migrations.0003_append_only")
    expected = {
        "audit_no_update": protection.UPDATE_TRIGGER,
        "audit_no_delete": protection.DELETE_TRIGGER,
        "audit_no_replace": protection.INSERT_TRIGGER,
    }
    alert_protection = import_module("apps.audit.migrations.0006_alert_protection")
    expected.update(
        {
            "alert_no_update": alert_protection.UPDATE_TRIGGER,
            "alert_no_delete": alert_protection.DELETE_TRIGGER,
            "alert_no_replace": alert_protection.INSERT_TRIGGER,
        }
    )
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name IN ('audit_auditevent','audit_securityalert')"
        )
        present = dict(cursor.fetchall())
    if any(
        _normalized(present.get(name) or "") != _normalized(sql)
        for name, sql in expected.items()
    ):
        raise DatabaseError("audit_schema_unavailable")
