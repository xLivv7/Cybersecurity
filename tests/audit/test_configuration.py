"""Mandatory configuration, schema guards and private runtime locations."""

from io import StringIO

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction

from apps.audit.catalog import Action, Reason, Result
from apps.audit.configuration import validate_runtime
from apps.audit.models import AuditEvent
from apps.audit.recorder import AuditUnavailable, operator_context, record_event
from config.settings._audit import directory_from_environment, validate_directory


def test_local_default_and_production_require_an_explicit_directory(
    monkeypatch, tmp_path
):
    monkeypatch.delenv("AUDIT_INTEGRITY_DIR", raising=False)
    monkeypatch.delenv("AUDIT_ENABLED", raising=False)
    assert (
        directory_from_environment(tmp_path)
        == tmp_path / ".runtime" / "audit-integrity"
    )
    with pytest.raises(ImproperlyConfigured, match="AUDIT_INTEGRITY_DIR"):
        directory_from_environment(tmp_path, production=True)
    monkeypatch.setenv("AUDIT_INTEGRITY_DIR", str(tmp_path / "private"))
    assert directory_from_environment(tmp_path, production=True) == tmp_path / "private"


@pytest.mark.parametrize("value", ["relative/path", "", None, 123])
def test_invalid_directory_types_and_relative_paths(value, tmp_path):
    with pytest.raises(ImproperlyConfigured):
        validate_directory(value, base_dir=tmp_path, public_roots=[])


@pytest.mark.parametrize(
    "relative",
    [
        "static",
        "static/audit",
        "media/audit",
        ".git/audit",
        "docs/audit",
        ".runtime/public/audit",
    ],
)
def test_public_or_versioned_paths_are_rejected(relative, tmp_path):
    with pytest.raises(ImproperlyConfigured):
        validate_directory(
            tmp_path / relative,
            base_dir=tmp_path,
            public_roots=[
                tmp_path / "static",
                tmp_path / "media",
                tmp_path / ".runtime/public",
            ],
        )


def test_private_directory_is_valid_without_creation(tmp_path):
    path = tmp_path / ".runtime" / "private"
    assert (
        validate_directory(path, base_dir=tmp_path, public_roots=[tmp_path / "static"])
        == path
    )
    assert not path.exists()


def test_file_or_file_ancestor_is_not_a_directory(tmp_path):
    path = tmp_path / ".runtime" / "not-a-directory"
    path.parent.mkdir()
    path.write_text("not a directory", encoding="utf-8")
    for candidate in [path, path / "audit"]:
        with pytest.raises(ImproperlyConfigured):
            validate_directory(candidate, base_dir=tmp_path, public_roots=[])


@pytest.mark.parametrize("value", ["0", "false", "true", "1"])
def test_no_environment_off_switch(monkeypatch, tmp_path, value):
    monkeypatch.setenv("AUDIT_ENABLED", value)
    with pytest.raises(ImproperlyConfigured, match="obowiązkowy"):
        directory_from_environment(tmp_path)


def test_runtime_rejects_disabled_timezones_and_off_switch(settings):
    settings.AUDIT_ENABLED = False
    with pytest.raises(ImproperlyConfigured, match="obowiązkowy"):
        validate_runtime()
    del settings.AUDIT_ENABLED
    settings.USE_TZ = False
    with pytest.raises(ImproperlyConfigured, match="USE_TZ"):
        validate_runtime()


def test_removing_audit_app_is_not_a_supported_mode(settings):
    with pytest.raises(ImproperlyConfigured, match="apps.audit"):
        settings.INSTALLED_APPS = [
            name for name in settings.INSTALLED_APPS if "apps.audit" not in name
        ]


def test_runtime_rejects_database_routing(settings):
    settings.DATABASE_ROUTERS = [object()]
    with pytest.raises(ImproperlyConfigured, match="wspólnej bazy"):
        validate_runtime()


@pytest.mark.django_db
def test_database_check_confirms_real_guards():
    output = StringIO()
    call_command("check_audit", stdout=output)
    assert "Ochrona tabeli audytu jest kompletna" in output.getvalue()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "guard", ["audit_no_update", "audit_no_delete", "audit_no_replace"]
)
def test_missing_guard_fails_explicit_check_and_write(guard):
    count = AuditEvent.objects.count()
    # Roll back deliberate corruption, keeping guards installed for other tests.
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(f"DROP TRIGGER {guard}")
        with pytest.raises(CommandError, match="audit.E001"):
            call_command("check_audit", stdout=StringIO())
        with pytest.raises(AuditUnavailable):
            record_event(
                operator_context(),
                Action.LOGIN,
                Result.FAILURE,
                Reason.INVALID_CREDENTIALS,
            )
        assert AuditEvent.objects.count() == count
        transaction.set_rollback(True)


@pytest.mark.django_db
def test_a_guard_with_the_correct_name_but_wrong_body_is_rejected():
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("DROP TRIGGER audit_no_delete")
            cursor.execute(
                "CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_auditevent BEGIN SELECT 1; END;"
            )
        with pytest.raises(AuditUnavailable):
            record_event(
                operator_context(),
                Action.LOGIN,
                Result.FAILURE,
                Reason.INVALID_CREDENTIALS,
            )
        transaction.set_rollback(True)


@pytest.mark.parametrize("value", ["", "relative/path"])
def test_production_settings_reject_bad_path_in_a_fresh_process(value, tmp_path):
    # Reuse the existing subprocess harness; it never reads .env in production.
    from test_settings import NO_DOTENV, run_settings

    result = run_settings(
        "production",
        variables={
            "DJANGO_SECRET_KEY": "Valid12345" * 10,
            "DJANGO_ALLOWED_HOSTS": "identity.example",
            "AUDIT_INTEGRITY_DIR": value,
        },
        bootstrap=NO_DOTENV,
    )
    assert result.returncode != 0
    assert "AUDIT_INTEGRITY_DIR" in result.stderr


def test_startup_rejects_missing_audit_without_connecting_to_database():
    from test_settings import run_settings

    result = run_settings(
        "test",
        code="import django; django.setup()",
        bootstrap="import config.settings.base as base\nbase.INSTALLED_APPS = [name for name in base.INSTALLED_APPS if 'apps.audit' not in name]",
    )
    assert result.returncode != 0
    assert "apps.audit" in result.stderr


def test_fresh_database_can_migrate_with_system_checks_enabled():
    from test_settings import run_settings

    result = run_settings(
        "test",
        code="""
import django
django.setup()
from django.core.management import call_command
from django.core.management.base import CommandError
try:
    call_command('check_audit')
except CommandError:
    pass
else:
    raise AssertionError('An unmigrated DB must not pass the audit check')
call_command('migrate', verbosity=0, interactive=False, skip_checks=False)
call_command('check_audit')
""",
    )
    assert result.returncode == 0, result.stderr
    assert "Ochrona tabeli audytu jest kompletna" in result.stdout
