"""Real commits, rollback, process locks and failures on disposable SQLite."""

import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError, connection, transaction

from apps.audit import checkpoints
from apps.audit.catalog import Action, Reason, Result
from apps.audit.integrity import daily_manifest
from apps.audit.models import AuditCheckpoint, AuditEvent
from apps.audit.recorder import AuditUnavailable, operator_context, record_event

pytestmark = pytest.mark.django_db(transaction=True)


def append():
    return record_event(
        operator_context(), Action.ADMIN_RECOVERED, Result.FAILURE, Reason.CONFLICT
    )


def files(settings):
    return {
        p.name: p.read_bytes()
        for p in Path(settings.AUDIT_INTEGRITY_DIR).glob("*.json")
    }


def test_real_commit_all_events_and_outer_rollback(file_database, settings):
    before = files(settings)
    count = AuditEvent.objects.count()
    with pytest.raises(ValueError), transaction.atomic():
        append()
        append()
        raise ValueError("rollback")
    assert files(settings) == before and AuditEvent.objects.count() == count
    assert AuditCheckpoint.objects.get().pending is None
    with transaction.atomic():
        append()
        append()
        assert files(settings) == before
    assert checkpoints.inspect_integrity().status == "intact"
    assert AuditCheckpoint.objects.get().confirmed == daily_manifest()
    assert AuditEvent.objects.count() == count + 2


def test_failure_after_pending_preparation_rolls_back_everything(
    file_database, settings
):
    before = files(settings)
    count = AuditEvent.objects.count()
    original = checkpoints.prepare_commit

    def fail():
        original()
        raise OperationalError("injected before commit")

    with (
        patch.object(checkpoints, "prepare_commit", fail),
        pytest.raises(AuditUnavailable),
    ):
        append()
    assert AuditEvent.objects.count() == count and files(settings) == before
    assert AuditCheckpoint.objects.get().pending is None
    assert checkpoints.inspect_integrity().status == "intact"


@pytest.mark.parametrize("phase", ["before_files", "after_day", "after_inventory"])
def test_post_commit_failure_has_durable_pending_and_exact_recovery(
    file_database, settings, phase
):
    count = AuditEvent.objects.count()
    before = files(settings)
    original_file = checkpoints.atomic_file

    def fail_file(path, value):
        if phase == "before_files" or Path(path).name == "inventory.json":
            raise OSError("injected disk failure")
        original_file(path, value)

    def fail_after_inventory(manifest):
        checkpoints.publish(manifest)
        raise OSError("injected before confirmation")

    target = "finish_commit" if phase == "after_inventory" else "atomic_file"
    failure = fail_after_inventory if phase == "after_inventory" else fail_file
    with patch.object(checkpoints, target, failure), pytest.raises(AuditUnavailable):
        append()
    assert AuditEvent.objects.count() == count + 1
    pending = checkpoints.authenticated_pending(AuditCheckpoint.objects.get())
    assert pending == daily_manifest()
    assert checkpoints.inspect_integrity().status == "unconfirmed"
    with pytest.raises(AuditUnavailable):
        append()
    if phase == "before_files":
        assert files(settings) == before
    checkpoints.recover()
    assert AuditCheckpoint.objects.get().pending is None
    assert AuditCheckpoint.objects.get().confirmed == pending
    assert checkpoints.inspect_integrity().status == "intact"


def corrupt_first():
    from importlib import import_module

    protection = import_module("apps.audit.migrations.0003_append_only")
    with connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER audit_no_update")
        cursor.execute(
            "UPDATE audit_auditevent SET actor_label='changed operator' WHERE id=(SELECT MIN(id) FROM audit_auditevent)"
        )
        cursor.execute(protection.UPDATE_TRIGGER)


def test_pending_recovery_cannot_bless_changed_protected_prefix(
    file_database, settings
):
    with (
        patch.object(checkpoints, "publish", side_effect=OSError()),
        pytest.raises(AuditUnavailable),
    ):
        append()
    before = files(settings)
    corrupt_first()
    with pytest.raises(ValueError):
        checkpoints.recover()
    assert (
        files(settings) == before and AuditCheckpoint.objects.get().pending is not None
    )
    assert checkpoints.inspect_integrity().status == "tampered"


def test_new_legal_event_does_not_hide_tampering_or_missing_files(
    file_database, settings
):
    corrupt_first()
    before = files(settings)
    count = AuditEvent.objects.count()
    with pytest.raises(AuditUnavailable):
        append()
    assert files(settings) == before and AuditEvent.objects.count() == count
    assert checkpoints.inspect_integrity().status == "tampered"


def test_explicit_initialization_never_reinitializes_existing_trust(
    file_database, settings
):
    before = files(settings)
    with pytest.raises(CommandError):
        call_command("init_audit_integrity")
    with pytest.raises(CommandError):
        call_command("init_audit_integrity", trust_current_history=True)
    Path(settings.AUDIT_INTEGRITY_DIR, "inventory.json").unlink()
    with pytest.raises(CommandError):
        call_command("init_audit_integrity", trust_current_history=True)
    with pytest.raises(AuditUnavailable):
        append()
    assert checkpoints.inspect_integrity().status == "unconfirmed"
    assert all(
        value == files(settings)[name]
        for name, value in before.items()
        if name != "inventory.json"
    )


def test_two_processes_serialize_and_do_not_lose_checkpoints(
    file_database, settings, tmp_path
):
    script = """
import os, sys, time
os.environ['DJANGO_SETTINGS_MODULE']='config.settings.test'
import config.settings.test as config
config.DATABASES['default']['NAME']=sys.argv[1]
config.AUDIT_INTEGRITY_DIR=sys.argv[2]
import django
django.setup()
from apps.audit.recorder import record_event, operator_context
from apps.audit.catalog import Action, Result, Reason
from pathlib import Path
print('READY',flush=True)
deadline=time.monotonic()+15
while not Path(sys.argv[3]).exists():
    if time.monotonic()>deadline: raise RuntimeError('barrier timeout')
    time.sleep(0.01)
for i in range(3):
    record_event(operator_context(),Action.ADMIN_RECOVERED,Result.FAILURE,Reason.CONFLICT)
"""
    barrier = tmp_path / "start"
    count = AuditEvent.objects.count()
    environment = {**os.environ, "PYTHONUTF8": "1"}
    processes = [
        subprocess.Popen(
            [
                sys.executable,
                "-c",
                script,
                str(file_database),
                str(settings.AUDIT_INTEGRITY_DIR),
                str(barrier),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=environment,
        )
        for _ in range(2)
    ]
    try:
        assert all(p.stdout.readline().strip() == "READY" for p in processes)
        barrier.touch()
        for process in processes:
            out, error = process.communicate(timeout=30)
            assert process.returncode == 0, error
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.communicate()
    assert AuditEvent.objects.count() == count + 6
    assert checkpoints.inspect_integrity().status == "intact"
    assert AuditCheckpoint.objects.get().confirmed == daily_manifest()


@pytest.mark.parametrize("phase", ["before_commit", "after_commit", "after_rename"])
def test_abrupt_process_exit_is_recoverable_without_resealing(
    file_database, settings, phase
):
    count = AuditEvent.objects.count()
    script = r"""
import os, sys
os.environ['DJANGO_SETTINGS_MODULE']='config.settings.test'
import config.settings.test as config
config.DATABASES['default']['NAME']=sys.argv[1]
config.AUDIT_INTEGRITY_DIR=sys.argv[2]
import django
django.setup()
from apps.audit import checkpoints
from apps.audit.recorder import record_event, operator_context
from apps.audit.catalog import Action, Result, Reason
phase=sys.argv[3]
if phase=='before_commit':
    original=checkpoints.prepare_commit
    def fail():
        original()
        os._exit(23)
    checkpoints.prepare_commit=fail
elif phase=='after_commit':
    checkpoints.publish=lambda manifest: os._exit(23)
else:
    original=checkpoints.atomic_file
    def fail(path,value):
        original(path,value)
        os._exit(23)
    checkpoints.atomic_file=fail
record_event(operator_context(),Action.ADMIN_RECOVERED,Result.FAILURE,Reason.CONFLICT)
"""
    process = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(file_database),
            str(settings.AUDIT_INTEGRITY_DIR),
            phase,
        ],
        capture_output=True,
        timeout=30,
    )
    assert process.returncode == 23, process.stderr
    if phase == "before_commit":
        assert AuditEvent.objects.count() == count
        assert checkpoints.inspect_integrity().status == "intact"
    else:
        assert AuditEvent.objects.count() == count + 1
        assert checkpoints.inspect_integrity().status == "unconfirmed"
        checkpoints.recover()
        assert checkpoints.inspect_integrity().status == "intact"


def test_missing_baseline_requires_explicit_first_bootstrap(file_database, settings):
    AuditCheckpoint.objects.all().delete()
    for path in Path(settings.AUDIT_INTEGRITY_DIR).glob("*.json"):
        path.unlink()
    with pytest.raises(AuditUnavailable):
        append()
    call_command("init_audit_integrity", trust_current_history=True)
    assert checkpoints.inspect_integrity().status == "intact"


def test_database_only_forgery_of_pending_cannot_reseal_extra_event(
    file_database, settings
):
    fields = [
        field for field in AuditEvent._meta.concrete_fields if not field.primary_key
    ]
    columns = ", ".join(connection.ops.quote_name(field.column) for field in fields)
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO audit_auditevent ({columns}) SELECT {columns} FROM audit_auditevent ORDER BY id LIMIT 1"
        )
    checkpoint = AuditCheckpoint.objects.get()
    # An owner of SQLite can fabricate a structurally correct manifest, but
    # cannot authenticate it with the private file outside the database.
    forged = checkpoints.signed_pending(daily_manifest(), base=checkpoint.confirmed)
    forged["signature"] = "0" * 64
    AuditCheckpoint.objects.filter(pk=1).update(pending=forged)
    before = files(settings)
    with pytest.raises(ValueError):
        checkpoints.recover()
    assert files(settings) == before
    assert checkpoints.inspect_integrity().status != "intact"


def test_replayed_authentic_old_pending_cannot_roll_back_newer_files(
    file_database, settings
):
    with (
        patch.object(checkpoints, "publish", side_effect=OSError()),
        pytest.raises(AuditUnavailable),
    ):
        append()
    old = AuditCheckpoint.objects.get()
    checkpoints.recover()
    append()
    before = files(settings)
    protection = __import__("importlib").import_module(
        "apps.audit.migrations.0003_append_only"
    )
    with connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER audit_no_delete")
        cursor.execute(
            "DELETE FROM audit_auditevent WHERE id > %s",
            [old.pending["manifest"]["snapshot_id"]],
        )
        cursor.execute(protection.DELETE_TRIGGER)
    AuditCheckpoint.objects.filter(pk=1).update(
        confirmed=old.confirmed, pending=old.pending
    )
    assert checkpoints.authenticated_pending(AuditCheckpoint.objects.get()) is not None
    with pytest.raises(ValueError):
        checkpoints.recover()
    assert files(settings) == before


def test_missing_private_recovery_key_never_passes_or_recovers(file_database, settings):
    with (
        patch.object(checkpoints, "publish", side_effect=OSError()),
        pytest.raises(AuditUnavailable),
    ):
        append()
    (Path(settings.AUDIT_INTEGRITY_DIR) / ".recovery-key").unlink()
    before = files(settings)
    with pytest.raises(ValueError):
        checkpoints.recover()
    assert (
        checkpoints.inspect_integrity().status != "intact" and files(settings) == before
    )


def test_first_bootstrap_failure_can_recover_authenticated_missing_files(
    file_database, settings
):
    AuditCheckpoint.objects.all().delete()
    for path in Path(settings.AUDIT_INTEGRITY_DIR).glob("*.json"):
        path.unlink()
    with (
        patch.object(checkpoints, "publish", side_effect=OSError()),
        pytest.raises(OperationalError),
    ):
        checkpoints.initialize()
    assert checkpoints.inspect_integrity().status == "unconfirmed"
    checkpoints.recover()
    assert checkpoints.inspect_integrity().status == "intact"
