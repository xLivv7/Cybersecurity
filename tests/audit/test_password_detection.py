"""Variant 7: three qualified password failures across all contexts per user."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.test import Client, RequestFactory

from apps.audit.catalog import Action, Reason, Result
from apps.audit.checkpoints import inspect_integrity
from apps.audit.integrity import daily_manifest
from apps.audit.models import AuditCheckpoint, AuditEvent, DetectionState, SecurityAlert
from apps.audit.recorder import AuditUnavailable, record_event, request_context
from apps.security.selectors import get_security_settings
from apps.security.services import issue_temporary_credential
from tests.audit.process_helpers import audit_workers

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
OLD = "previous long password 123!"
NEW = "completely different passphrase 987!"
NEXT = "another unrelated passphrase 543!"


@pytest.fixture
def account(user_factory, clock):
    return user_factory(
        "worker",
        password=OLD,
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )


def emit(user, scope="full", reason=Reason.OLD_SECRET_INVALID, result=Result.FAILURE):
    return record_event(
        request_context(
            RequestFactory().post("/password/change/"),
            actor=user,
            target=user,
            scope=scope,
        ),
        Action.PASSWORD_CHANGE,
        result,
        reason,
    )


@pytest.mark.parametrize("count", [2, 3, 4])
def test_two_three_four_one_alert(count, account, clock):
    sources = [emit(account) for _ in range(count)]
    assert SecurityAlert.objects.count() == int(count >= 3)
    if count >= 3:
        alert = SecurityAlert.objects.get()
        assert (
            alert.rule == "password_failures"
            and alert.count == 3
            and alert.window_seconds == 600
        )
        assert alert.source_event_id == sources[2].pk
        assert alert.audit_event.target_id == account.pk
        assert AuditEvent.objects.filter(action=Action.ALERT).count() == 1


@pytest.mark.parametrize(
    "elapsed,expected",
    [(timedelta(seconds=600), 0), (timedelta(seconds=600, microseconds=-1), 1)],
)
def test_exact_ten_minute_open_boundary(account, clock, elapsed, expected):
    for _ in range(2):
        emit(account)
    clock.advance(elapsed)
    emit(account)
    assert SecurityAlert.objects.count() == expected


@pytest.mark.parametrize(
    "reason",
    [
        Reason.FORM_INVALID,
        Reason.OLD_SECRET_INVALID,
        Reason.POLICY_REJECTED,
        Reason.CAPTCHA_INVALID,
        Reason.VALIDATION_REJECTED,
    ],
)
def test_user_failure_reasons_qualify(reason, account):
    for _ in range(3):
        emit(account, reason=reason)
    assert SecurityAlert.objects.count() == 1


@pytest.mark.parametrize(
    "reason", [Reason.CAPTCHA_UNAVAILABLE, Reason.CONFLICT, Reason.FORBIDDEN]
)
def test_infrastructure_and_no_context_do_not_qualify(reason, account):
    for _ in range(4):
        emit(account, reason=reason)
    assert not SecurityAlert.objects.exists() and not DetectionState.objects.exists()
    for _ in range(4):
        emit(account, scope="")
    assert not DetectionState.objects.exists()


def test_subjects_and_success_do_not_reset_history(account, user_factory, clock):
    other = user_factory("other")
    for user in [account, other]:
        for _ in range(2):
            emit(user)
    emit(account, result=Result.SUCCESS, reason=Reason.ACCEPTED)
    emit(account, scope="RESET")
    assert SecurityAlert.objects.get().source_event.target_id == account.pk
    clock.advance(timedelta(seconds=600))
    for _ in range(3):
        emit(account)
    assert SecurityAlert.objects.count() == 2


@pytest.mark.parametrize("mode", ["full", "INITIAL", "RESET", "EXPIRED"])
def test_each_real_form_counts_once_per_post_and_excludes_get_csrf_and_outage(
    mode, admin_factory, client, clock
):
    user = admin_factory(
        password=OLD,
        credential_mode="INITIAL" if mode == "INITIAL" else "PERMANENT",
        password_changed_at=clock.now(),
    )
    secret = OLD
    if mode == "RESET":
        secret = issue_temporary_credential(user.pk).secret
    if mode == "EXPIRED":
        policy = get_security_settings()
        policy.password_max_age_days = 1
        policy.save()
        clock.advance(timedelta(days=1))
    assert (
        client.post("/login/", {"login": "ADMIN", "password": secret}).status_code
        == 302
    )
    path = "/password/change/" if mode == "full" else "/password/required/"
    assert client.get(path).status_code == 200
    strict = Client(enforce_csrf_checks=True)
    strict.cookies = client.cookies
    assert (
        strict.post(
            path, {"old_secret": secret, "new_secret": NEW, "confirmation": NEW}
        ).status_code
        == 403
    )
    with patch(
        "apps.security.captcha._siteverify", side_effect=TimeoutError("PRIVATE_OUTAGE")
    ):
        client.post(
            path, {"old_secret": secret, "new_secret": NEW, "confirmation": NEW}
        )
    assert not SecurityAlert.objects.exists() and not DetectionState.objects.exists()
    for index in range(3):
        # A token rejection writes both captcha_rejected and password_change;
        # only the latter qualifies, exactly once.
        response = client.post(
            path,
            {
                "old_secret": secret,
                "new_secret": NEW,
                "confirmation": NEW,
                "cf-turnstile-response": "PRIVATE_BAD_TOKEN",
            },
        )
        assert response.status_code == 200
        assert SecurityAlert.objects.count() == int(index == 2)
    assert AuditEvent.objects.filter(action=Action.PASSWORD_CHANGE).count() == 4
    assert SecurityAlert.objects.get().source_event.scope == mode
    serialized = (
        str(list(AuditEvent.objects.values()))
        + str(list(SecurityAlert.objects.values()))
        + str(list(DetectionState.objects.values()))
    )
    for value in [secret, NEW, "PRIVATE_BAD_TOKEN", "PRIVATE_OUTAGE", user.password]:
        assert value not in serialized


def test_real_context_transitions_share_identity_even_after_success_and_reset(
    admin_factory, client, clock
):
    user = admin_factory(password=OLD)

    def login(secret):
        assert (
            client.post("/login/", {"login": "ADMIN", "password": secret}).status_code
            == 302
        )

    def reject(path):
        assert (
            client.post(
                path,
                {
                    "old_secret": "PRIVATE_WRONG_OLD",
                    "new_secret": NEW,
                    "confirmation": NEW,
                },
            ).status_code
            == 200
        )

    def accept(path, old, new):
        assert (
            client.post(
                path, {"old_secret": old, "new_secret": new, "confirmation": new}
            ).url
            == "/login/?changed=1"
        )

    login(OLD)
    reject("/password/required/")
    accept("/password/required/", OLD, NEW)
    login(NEW)
    reject("/password/change/")
    issued = issue_temporary_credential(user.pk)
    login(issued.secret)
    reject("/password/required/")
    assert SecurityAlert.objects.count() == 1
    accept("/password/required/", issued.secret, NEXT)
    policy = get_security_settings()
    policy.password_max_age_days = 1
    policy.save()
    type(user).objects.filter(pk=user.pk).update(
        password_changed_at=clock.now() - timedelta(days=365)
    )
    login(NEXT)
    reject("/password/required/")
    failures = AuditEvent.objects.filter(
        action=Action.PASSWORD_CHANGE, result=Result.FAILURE
    )
    assert {row.scope for row in failures} == {"full", "INITIAL", "RESET", "EXPIRED"}
    assert SecurityAlert.objects.count() == 1 and failures.count() == 4


def test_two_processes_do_not_duplicate_password_alert(
    file_database, account, clock, settings, tmp_path
):
    for _ in range(2):
        emit(account)
    audit_workers(
        file_database,
        settings.AUDIT_INTEGRITY_DIR,
        tmp_path,
        moment=clock.now(),
        action=Action.PASSWORD_CHANGE,
        reason=Reason.OLD_SECRET_INVALID,
        user_id=account.pk,
    )
    assert SecurityAlert.objects.count() == 1
    assert AuditEvent.objects.filter(action=Action.PASSWORD_CHANGE).count() == 4
    assert (
        AuditCheckpoint.objects.get().confirmed == daily_manifest()
        and inspect_integrity().status == "intact"
    )


def test_alert_storage_failure_rolls_back_third_result_and_state(
    file_database, account
):
    for _ in range(2):
        emit(account)
    before = AuditCheckpoint.objects.get().confirmed
    with (
        patch(
            "apps.audit.detection.SecurityAlert.objects.create",
            side_effect=OperationalError("PRIVATE_DB_FAILURE"),
        ),
        pytest.raises(AuditUnavailable),
    ):
        emit(account)
    assert daily_manifest() == before and not SecurityAlert.objects.exists()
    assert not DetectionState.objects.get().active
    emit(account)
    assert inspect_integrity().status == "intact"
