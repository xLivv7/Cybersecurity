"""Whole-journal verification remains useful after evidence of interference."""

import json
from datetime import timedelta
from importlib import import_module
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import Client

from apps.audit import checkpoints
from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.audit.recorder import AuditUnavailable, operator_context, record_event
from apps.audit.verification import verify_journal
from apps.security.services import issue_temporary_credential

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.usefixtures("captcha_success"),
]
URL = "/management/audit/verify/"
PASSWORD = "long previous passphrase"


def append(clock):
    return record_event(
        operator_context(), Action.ADMIN_RECOVERED, Result.FAILURE, Reason.CONFLICT
    )


def test_intact_check_includes_own_results_in_following_checkpoint(file_database):
    previous = AuditEvent.objects.count()
    for index in range(2):
        result = verify_journal()
        assert result.status == "intact" and result.audit_recorded
        assert result.count == previous + index
        event = AuditEvent.objects.latest("id")
        assert (
            event.action == Action.INTEGRITY_CHECKED
            and event.metadata["snapshot_id"] < event.pk
        )
        assert event.metadata["status"] == "intact"
        assert checkpoints.inspect_integrity().status == "intact"


@pytest.mark.parametrize(
    "damage",
    [
        "changed",
        "deleted",
        "whole_day",
        "missing_day_file",
        "invalid_day_file",
        "inventory",
        "extra_file",
    ],
)
def test_damage_remains_visible_after_system_results_and_new_write(
    file_database, settings, clock, damage
):
    first = append(clock)
    clock.advance(timedelta(days=1))
    second = append(clock)
    directory = Path(settings.AUDIT_INTEGRITY_DIR)
    if damage in {"changed", "deleted", "whole_day"}:
        protection = import_module("apps.audit.migrations.0003_append_only")
        with connection.cursor() as cursor:
            cursor.execute(
                "DROP TRIGGER audit_no_update"
                if damage == "changed"
                else "DROP TRIGGER audit_no_delete"
            )
            if damage == "changed":
                cursor.execute(
                    "UPDATE audit_auditevent SET target_label='' , actor_label='altered' WHERE id=%s",
                    [first.pk],
                )
            elif damage == "deleted":
                cursor.execute("DELETE FROM audit_auditevent WHERE id=%s", [first.pk])
            else:
                cursor.execute(
                    "DELETE FROM audit_auditevent WHERE id IN (%s)", [second.pk]
                )
            cursor.execute(
                protection.UPDATE_TRIGGER
                if damage == "changed"
                else protection.DELETE_TRIGGER
            )
    elif damage == "missing_day_file":
        next(directory.glob("*.sha256.json")).unlink()
    elif damage == "invalid_day_file":
        next(directory.glob("*.sha256.json")).write_text("{broken", encoding="utf-8")
    elif damage == "inventory":
        (directory / "inventory.json").unlink()
    else:
        (directory / "2020-01-01.sha256.json").write_text("{}", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in directory.glob("*.json")}
    expected = (
        "tampered" if damage in {"changed", "deleted", "whole_day"} else "unconfirmed"
    )
    for _ in range(2):
        result = verify_journal()
        assert result.status != "intact" and result.audit_recorded
        if damage in {"changed", "deleted", "whole_day"}:
            assert result.status == expected and result.day
        event = AuditEvent.objects.latest("id")
        assert event.action == Action.INTEGRITY_CHECKED and event.actor_kind == "system"
        assert event.result == Result.FAILURE
        with pytest.raises(AuditUnavailable):
            append(clock)
    assert {p.name: p.read_bytes() for p in directory.glob("*.json")} == before
    with pytest.raises(CommandError):
        call_command("verify_audit_integrity", stdout=StringIO())


@pytest.mark.parametrize("phase", ["before_files", "after_day", "after_inventory"])
def test_pending_verification_adds_only_known_diagnostic_and_preserves_recovery(
    file_database, clock, phase
):
    original_file = checkpoints.atomic_file

    def fail_file(path, value):
        if Path(path).name == "inventory.json":
            raise OSError()
        original_file(path, value)

    def fail_inventory(manifest):
        checkpoints.publish(manifest)
        raise OSError()

    def fail_publish(manifest):
        raise OSError()

    target, failure = {
        "before_files": ("publish", fail_publish),
        "after_day": ("atomic_file", fail_file),
        "after_inventory": ("finish_commit", fail_inventory),
    }[phase]
    with patch.object(checkpoints, target, failure), pytest.raises(AuditUnavailable):
        append(clock)
    for _ in range(2):
        result = verify_journal()
        assert result.status == "unconfirmed" and result.audit_recorded
    checkpoints.recover()
    assert checkpoints.inspect_integrity().status == "intact"
    assert verify_journal().status == "intact"


def test_failure_to_record_check_is_unconfirmed_without_false_success(file_database):
    with patch("apps.audit.verification.record_event", side_effect=AuditUnavailable()):
        result = verify_journal()
    assert result.status == "unconfirmed" and not result.audit_recorded


def test_admin_post_csrf_get_and_snapshot_independent_of_submitted_filters(
    file_database, admin_factory, client, clock
):
    admin_factory(
        password=PASSWORD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    assert client.get(URL).status_code == 405
    strict = Client(enforce_csrf_checks=True)
    strict.cookies = client.cookies
    denied = strict.post(URL, {})
    assert denied.status_code == 403 and "no-store" in denied["Cache-Control"]
    before = AuditEvent.objects.count()
    response = client.post(
        URL, {"action": "nonsense", "snapshot": "pretend", "from_date": "invalid"}
    )
    assert response.status_code == 200 and "Dziennik nienaruszony" in response.text
    result = response.context["integrity"]
    assert result.count == before and result.audit_recorded
    assert "no-store" in response["Cache-Control"]
    assert checkpoints.inspect_integrity().status == "intact"


@pytest.mark.parametrize("role", ["MANAGER", "EDITOR", "EMPLOYEE", "READER"])
def test_other_roles_cannot_verify_or_see_button(
    file_database, user_factory, client, clock, role
):
    user_factory(
        "reader",
        password=PASSWORD,
        role=role,
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )
    client.post("/login/", {"login": "reader", "password": PASSWORD})
    assert "Sprawdź integralność dziennika" not in client.get("/").text
    assert client.post(URL, {}).status_code == 403
    assert not AuditEvent.objects.filter(action=Action.INTEGRITY_CHECKED).exists()


@pytest.mark.parametrize("mode", ["INITIAL", "RESET", "EXPIRED"])
def test_limited_admin_cannot_verify(file_database, admin_factory, client, clock, mode):
    user = admin_factory(
        password=PASSWORD,
        credential_mode="INITIAL" if mode == "INITIAL" else "PERMANENT",
        password_changed_at=clock.now(),
    )
    secret = PASSWORD
    if mode == "RESET":
        secret = issue_temporary_credential(user.pk).secret
    if mode == "EXPIRED":
        from apps.security.models import SecuritySettings

        SecuritySettings.objects.filter(pk=1).update(password_max_age_days=1)
        clock.advance(timedelta(days=1))
    client.post("/login/", {"login": "ADMIN", "password": secret})
    assert client.post(URL, {}).url == "/password/required/"
    assert not AuditEvent.objects.filter(action=Action.INTEGRITY_CHECKED).exists()


def test_operator_command_audits_and_outputs_machine_readable_status(file_database):
    output = StringIO()
    call_command("verify_audit_integrity", stdout=output)
    assert json.loads(output.getvalue())["status"] == "intact"
    assert checkpoints.inspect_integrity().status == "intact"


def test_existing_admin_can_check_from_dashboard_after_missing_file(
    file_database, admin_factory, client, clock, settings
):
    admin_factory(
        password=PASSWORD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    (Path(settings.AUDIT_INTEGRITY_DIR) / "inventory.json").unlink()
    assert "Sprawdź integralność dziennika" in client.get("/").text
    response = client.post(URL, {})
    assert (
        response.status_code == 200
        and "Nie można potwierdzić integralności" in response.text
    )
    assert response.context["integrity"].audit_recorded
    assert not (Path(settings.AUDIT_INTEGRITY_DIR) / "inventory.json").exists()


@pytest.mark.parametrize("value", [[], {"version": True}, {"version": 999}])
def test_invalid_baseline_schema_never_passes_or_crashes(file_database, value):
    from apps.audit.models import AuditCheckpoint

    AuditCheckpoint.objects.filter(pk=1).update(
        confirmed=value, pending={"invalid": True}
    )
    result = verify_journal()
    assert result.status == "unconfirmed" and result.audit_recorded


def test_windows_sharing_conflict_has_bounded_publication_retry(tmp_path):
    path = tmp_path / "checkpoint.json"
    original = checkpoints.os.replace
    calls = []

    def busy_then_ready(source, destination):
        calls.append(1)
        if len(calls) < 3:
            error = PermissionError("synthetic sharing conflict")
            error.winerror = 32
            raise error
        original(source, destination)

    with (
        patch.object(checkpoints.os, "replace", busy_then_ready),
        patch.object(checkpoints.time, "sleep"),
    ):
        checkpoints.atomic_file(path, {"test": True})
    assert len(calls) == 3 and path.read_bytes() == b'{"test":true}\n'


def test_integrity_failure_blocks_protected_http_and_direct_document_changes(
    file_database, admin_factory, user_factory, client, clock, settings
):
    from apps.documents.models import Document
    from apps.documents.services import create_document

    admin_factory(
        password=PASSWORD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    editor = user_factory(
        "editor",
        role="EDITOR",
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    (Path(settings.AUDIT_INTEGRITY_DIR) / "inventory.json").unlink()
    for url in [
        "/documents/",
        "/management/users/",
        "/management/security/",
        "/management/audit/",
    ]:
        response = client.get(url)
        assert response.status_code == 503 and "no-store" in response["Cache-Control"]
    with pytest.raises(AuditUnavailable):
        create_document(editor, title="blocked title", body="blocked body")
    assert not Document.objects.filter(title="blocked title").exists()
    assert client.get("/").status_code == 200
    assert client.post(URL, {}).context["integrity"].status != "intact"
    assert client.post("/logout/", {}).status_code == 302


@pytest.mark.parametrize("pending", [False, True])
def test_unreadable_timestamp_still_returns_controlled_unconfirmed_result(
    file_database, admin_factory, client, clock, pending
):
    admin_factory(
        password=PASSWORD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    if pending:
        with (
            patch.object(checkpoints, "publish", side_effect=OSError()),
            pytest.raises(AuditUnavailable),
        ):
            record_event(
                operator_context(),
                Action.ADMIN_RECOVERED,
                Result.FAILURE,
                Reason.CONFLICT,
            )
    protection = import_module("apps.audit.migrations.0003_append_only")
    with connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER audit_no_update")
        cursor.execute(
            "UPDATE audit_auditevent SET occurred_at='not-a-date' WHERE id=(SELECT MIN(id) FROM audit_auditevent)"
        )
        cursor.execute(protection.UPDATE_TRIGGER)
    response = client.post(URL, {})
    assert (
        response.status_code == 200
        and response.context["integrity"].status == "unconfirmed"
    )
    assert response.context["integrity"].audit_recorded
    assert client.get("/documents/").status_code == 503
