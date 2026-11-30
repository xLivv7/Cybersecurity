"""Fixed 5/300 rule, real login sources, transactional alerts and persistent state."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import IntegrityError, OperationalError, connection, transaction
from django.test import RequestFactory

from apps.audit.catalog import Action, Reason, Result
from apps.audit.checkpoints import inspect_integrity
from apps.audit.detection import evaluate
from apps.audit.integrity import daily_manifest
from apps.audit.models import (
    AuditCheckpoint,
    AuditEvent,
    DetectionState,
    ImmutableAuditError,
    SecurityAlert,
)
from apps.audit.recorder import (
    AuditContext,
    AuditUnavailable,
    record_event,
    request_context,
)
from apps.security.selectors import get_security_settings

pytestmark = pytest.mark.django_db


def emit(
    login="unknown-account",
    action=Action.LOGIN,
    result=Result.FAILURE,
    reason=Reason.INVALID_CREDENTIALS,
):
    return record_event(
        request_context(RequestFactory().post("/login/"), login=login),
        action,
        result,
        reason,
    )


@pytest.mark.parametrize("count", [4, 5, 6])
def test_four_five_six_and_one_audited_alert(count, clock):
    sources = [emit() for _ in range(count)]
    assert SecurityAlert.objects.count() == int(count >= 5)
    if count >= 5:
        alert = SecurityAlert.objects.get()
        assert alert.source_event_id == sources[4].pk
        assert alert.count == 5 and alert.window_seconds == 300
        assert alert.audit_event.metadata["source_event_id"] == sources[4].pk
        assert alert.audit_event.actor_kind == "system"
        assert (
            alert.audit_event.metadata["first_at"] == sources[0].occurred_at.isoformat()
        )
        assert AuditEvent.objects.filter(action=Action.ALERT).count() == 1


@pytest.mark.parametrize(
    "elapsed,expected",
    [(timedelta(seconds=300), 0), (timedelta(seconds=300, microseconds=-1), 1)],
)
def test_exact_open_lower_boundary(elapsed, expected, clock):
    for _ in range(4):
        emit()
    clock.advance(elapsed)
    emit()
    assert SecurityAlert.objects.count() == expected


def test_normalization_unknown_login_and_independent_identities(clock):
    for login in [
        " PRIVATE-UNKNOWN ",
        "private-unknown",
        "Private-Unknown",
        "PRIVATE-UNKNOWN",
        "private-unknown",
    ]:
        emit(login)
    for _ in range(4):
        emit("other")
    assert SecurityAlert.objects.count() == 1 and DetectionState.objects.count() == 2
    assert SecurityAlert.objects.get().source_event.target_id is None
    data = str(list(AuditEvent.objects.values())) + str(
        list(DetectionState.objects.values())
    )
    assert "PRIVATE-UNKNOWN" not in data and "private-unknown" not in data


@pytest.mark.parametrize(
    "action,reason",
    [
        (Action.CAPTCHA_REJECTED, Reason.CAPTCHA_INVALID),
        (Action.HONEYPOT, Reason.HONEYPOT),
        (Action.LOGIN_BLOCKED, Reason.ACCOUNT_LOCKED),
        (Action.LOGIN, Reason.FORM_INVALID),
        (Action.LOGIN, Reason.CAPTCHA_UNAVAILABLE),
        (Action.LOGIN, Reason.CONFLICT),
    ],
)
def test_other_failures_do_not_count(action, reason, clock):
    for _ in range(6):
        emit(action=action, reason=reason)
    assert not SecurityAlert.objects.exists() and not DetectionState.objects.exists()


def test_success_does_not_clear_history_and_rearm_after_window(clock):
    for _ in range(4):
        emit()
    emit(result=Result.SUCCESS, reason=Reason.ACCEPTED)
    emit()
    assert SecurityAlert.objects.count() == 1
    clock.advance(timedelta(seconds=300))
    emit()
    assert not DetectionState.objects.get().active
    for _ in range(4):
        emit()
    assert SecurityAlert.objects.count() == 2


def test_duplicate_evaluation_and_restart_keep_deduplication(file_database, clock):
    for _ in range(5):
        last = emit()
    with transaction.atomic():
        evaluate(last)
    connection.close()
    emit()
    assert SecurityAlert.objects.count() == 1 and DetectionState.objects.get().active
    assert inspect_integrity().status == "intact"


@pytest.mark.parametrize("limit", [5, 8, 2])
@pytest.mark.usefixtures("captcha_success")
def test_real_login_threshold_independent_of_account_lock(
    limit, user_factory, client, clock
):
    user_factory(
        "worker",
        password="known previous long passphrase",
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )
    policy = get_security_settings()
    policy.login_failure_limit = limit
    policy.save()
    for _ in range(6):
        client.post(
            "/login/", {"login": " WORKER ", "password": "incorrect supplied value"}
        )
    assert AuditEvent.objects.filter(
        action=Action.LOGIN, reason=Reason.INVALID_CREDENTIALS
    ).count() == min(limit, 6)
    assert SecurityAlert.objects.count() == int(limit >= 5)
    assert AuditEvent.objects.filter(action=Action.ACCOUNT_LOCKED).count() == int(
        limit <= 6
    )


def test_fifth_source_alert_state_and_checkpoint_share_commit_and_rollback(
    file_database, clock, settings
):
    from pathlib import Path

    for _ in range(4):
        emit()
    before = AuditCheckpoint.objects.get().confirmed
    file_before = {
        p.name: p.read_bytes()
        for p in Path(settings.AUDIT_INTEGRITY_DIR).glob("*.json")
    }
    with (
        patch(
            "apps.audit.detection.SecurityAlert.objects.create",
            side_effect=OperationalError("PRIVATE_FAILURE"),
        ),
        pytest.raises(AuditUnavailable),
    ):
        emit()
    assert AuditCheckpoint.objects.get().confirmed == before
    assert daily_manifest() == before and not SecurityAlert.objects.exists()
    assert not DetectionState.objects.get().active
    assert {
        p.name: p.read_bytes()
        for p in Path(settings.AUDIT_INTEGRITY_DIR).glob("*.json")
    } == file_before
    source = emit()
    alert = SecurityAlert.objects.get()
    assert alert.source_event_id == source.pk and alert.audit_event_id > source.pk
    assert AuditCheckpoint.objects.get().confirmed == daily_manifest()
    assert inspect_integrity().status == "intact"


def test_alert_links_are_immutable_in_orm_and_sql(clock):
    for _ in range(5):
        emit()
    alert = SecurityAlert.objects.get()
    for operation in [
        lambda: alert.save(),
        lambda: alert.delete(),
        lambda: SecurityAlert.objects.all().delete(),
        lambda: SecurityAlert.objects.all().update(count=99),
    ]:
        with pytest.raises(ImmutableAuditError):
            operation()
    for sql in [
        "UPDATE audit_securityalert SET count=99",
        "DELETE FROM audit_securityalert",
        "INSERT OR REPLACE INTO audit_securityalert SELECT * FROM audit_securityalert",
    ]:
        with pytest.raises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(sql)
    assert SecurityAlert.objects.get().count == 5


@pytest.mark.parametrize(
    "guard", ["alert_no_update", "alert_no_delete", "alert_no_replace"]
)
def test_missing_alert_guard_stops_audited_write(guard, clock):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(f"DROP TRIGGER {guard}")
        with pytest.raises(AuditUnavailable):
            emit()
        transaction.set_rollback(True)


def test_two_processes_cross_threshold_once_with_shared_checkpoint(
    file_database, settings, tmp_path, clock
):
    from tests.audit.process_helpers import audit_workers

    context = AuditContext(identity_key="a" * 64)
    for _ in range(4):
        record_event(context, Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS)
    audit_workers(
        file_database,
        settings.AUDIT_INTEGRITY_DIR,
        tmp_path,
        moment=clock.now(),
        action=Action.LOGIN,
        reason=Reason.INVALID_CREDENTIALS,
    )
    assert AuditEvent.objects.filter(action=Action.LOGIN).count() == 6
    assert SecurityAlert.objects.count() == 1 and DetectionState.objects.count() == 1
    assert AuditCheckpoint.objects.get().confirmed == daily_manifest()
    assert inspect_integrity().status == "intact"


def test_future_events_are_not_in_the_current_window(clock):
    moment = clock.now()
    clock.advance(timedelta(seconds=1))
    for _ in range(4):
        emit()
    clock.set(moment)
    emit()
    assert not SecurityAlert.objects.exists()


def test_detection_window_crosses_utc_midnight(file_database, clock):
    from datetime import UTC, datetime

    clock.set(datetime(2026, 1, 1, 23, 59, tzinfo=UTC))
    for _ in range(4):
        emit()
    clock.advance(timedelta(minutes=1))
    emit()
    alert = SecurityAlert.objects.get()
    assert alert.first_at.date().isoformat() == "2026-01-01"
    assert alert.last_at.date().isoformat() == "2026-01-02"
    assert inspect_integrity().status == "intact"
