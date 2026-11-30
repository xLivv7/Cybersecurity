"""Shared account factories and a clock for tests using django.utils.timezone."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from importlib import import_module
from itertools import count
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.db import connections
from django.db.backends.sqlite3.operations import DatabaseOperations
from django.test import Client
from django.utils import timezone

from apps.audit.db.base import DatabaseWrapper


@pytest.fixture(scope="session", autouse=True)
def audit_test_database_cleanup():
    """Only pytest may dismantle audit guards for Django's full test DB flush.

    Application code and management commands keep the real SQL guards. Recreate
    them in the same flush so the next test still exercises database protection.
    """
    original = DatabaseOperations.sql_flush
    protection = import_module("apps.audit.migrations.0003_append_only")
    alert_protection = import_module("apps.audit.migrations.0006_alert_protection")

    def sql_flush(self, style, tables, *, reset_sequences=False, allow_cascade=False):
        statements = original(
            self,
            style,
            tables,
            reset_sequences=reset_sequences,
            allow_cascade=allow_cascade,
        )
        if "audit_auditevent" not in tables:
            return statements
        return [
            "DROP TRIGGER IF EXISTS audit_no_update;",
            "DROP TRIGGER IF EXISTS audit_no_delete;",
            "DROP TRIGGER IF EXISTS alert_no_update;",
            "DROP TRIGGER IF EXISTS alert_no_delete;",
            *statements,
            protection.UPDATE_TRIGGER,
            protection.DELETE_TRIGGER,
            alert_protection.UPDATE_TRIGGER,
            alert_protection.DELETE_TRIGGER,
        ]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(DatabaseOperations, "sql_flush", sql_flush)
        yield


class ControlledClock:
    def __init__(self):
        self._current = datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self._current

    def set(self, moment: datetime) -> None:
        if timezone.is_naive(moment):
            raise ValueError("Czas testowy musi zawierać strefę czasową.")
        self._current = moment.astimezone(UTC)

    def advance(self, delta: timedelta) -> None:
        self._current += delta


@pytest.fixture
def captcha_success(monkeypatch, settings):
    """Explicit regression fixture: synthetic tokens, real validation, no HTTP bypass."""
    from apps.security import captcha

    settings.TURNSTILE_SITE_KEY = "offline-fixture-site"
    settings.TURNSTILE_SECRET_KEY = "offline-fixture-secret"
    settings.TURNSTILE_ALLOWED_HOSTNAMES = ["testserver", "localhost", "127.0.0.1"]
    issued = {}
    original = Client.post

    def post(client, path, data=None, *args, **kwargs):
        action = {
            "/login/": "login",
            "/password/change/": "password_change",
            "/password/required/": "password_required",
        }.get(urlsplit(path).path)
        if action and (data is None or isinstance(data, dict)):
            data = (data or {}).copy()
            if captcha.TOKEN_FIELD not in data:
                token = uuid4().hex
                data[captcha.TOKEN_FIELD] = token
                issued[token] = action
        return original(client, path, data, *args, **kwargs)

    def verify(token):
        return {
            "success": token in issued,
            "hostname": "testserver",
            "action": issued.get(token),
            "challenge_ts": timezone.now().isoformat(),
        }

    monkeypatch.setattr(Client, "post", post)
    monkeypatch.setattr(captcha, "_siteverify", verify)


@pytest.fixture
def clock(monkeypatch):
    """Freeze timezone.now for this test; automatically restore it afterwards."""
    controlled = ControlledClock()
    monkeypatch.setattr(timezone, "now", controlled.now)
    return controlled


@pytest.fixture
def user_factory(db, django_user_model):
    """Create isolated accounts; omit password to keep it unusable by default."""
    sequence = count(1)

    def create_user(username=None, *, password=None, **fields):
        if username is None:
            username = f"user-{next(sequence)}"
        fields.setdefault("date_joined", timezone.now())
        return django_user_model.objects.create_user(
            username=username, password=password, **fields
        )

    return create_user


@pytest.fixture
def admin_factory(user_factory, django_user_model):
    """Create the single protected admin; the model still enforces uniqueness."""

    def create_admin(**fields):
        fields.setdefault("role", django_user_model.Role.ADMINISTRATOR)
        fields.setdefault("credential_mode", django_user_model.CredentialMode.INITIAL)
        return user_factory("ADMIN", **fields)

    return create_admin


@pytest.fixture
def admin(admin_factory):
    return admin_factory()


@pytest.fixture
def file_database(transactional_db, tmp_path, settings):
    """Keep pytest's original in-memory wrapper open and restore it afterwards."""
    original_connection = connections["default"]
    original_config = connections.databases["default"]
    configuration = deepcopy(original_connection.settings_dict)
    configuration["NAME"] = str(tmp_path / "concurrency.sqlite3")
    configuration["OPTIONS"]["timeout"] = 0.2
    file_connection = DatabaseWrapper(configuration, alias="default")
    connections.databases["default"] = configuration
    connections["default"] = file_connection
    try:
        call_command("migrate", verbosity=0, interactive=False)
        from apps.audit.checkpoints import initialize

        previous_directory = settings.AUDIT_INTEGRITY_DIR
        settings.AUDIT_INTEGRITY_DIR = tmp_path / "file-audit"
        initialize()
        try:
            yield configuration["NAME"]
        finally:
            settings.AUDIT_INTEGRITY_DIR = previous_directory
    finally:
        file_connection.close()
        connections["default"] = original_connection
        connections.databases["default"] = original_config


@pytest.fixture(autouse=True)
def isolated_audit_checkpoints(db, settings, tmp_path):
    """Explicitly bootstrap only disposable test data; never the local baseline."""
    from apps.audit.checkpoints import create_recovery_key, publish
    from apps.audit.integrity import daily_manifest
    from apps.audit.models import AuditCheckpoint

    settings.AUDIT_INTEGRITY_DIR = tmp_path / "audit-integrity"
    settings.AUDIT_INTEGRITY_DIR.mkdir()
    create_recovery_key()
    manifest = daily_manifest()
    AuditCheckpoint.objects.update_or_create(
        pk=1, defaults={"confirmed": manifest, "pending": None}
    )
    publish(manifest)
    connections["default"].audit_baseline = None
    yield
