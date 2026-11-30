"""Security boundaries and observable transactional outcomes of audit recording."""

import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, connection, transaction
from django.test import RequestFactory
from django.utils.html import conditional_escape

from apps.audit.catalog import Action, IPStatus, Reason, Result, Scope
from apps.audit.models import AuditEvent, ImmutableAuditError
from apps.audit.recorder import (
    AuditUnavailable,
    audited_operation,
    operator_context,
    record_event,
    request_context,
)
from apps.security.login_keys import login_identity_key
from apps.security.models import SecuritySettings

pytestmark = pytest.mark.django_db


def append(context=None, **kwargs):
    return record_event(
        context or operator_context(),
        Action.LOGIN,
        Result.FAILURE,
        Reason.INVALID_CREDENTIALS,
        **kwargs,
    )


@pytest.mark.parametrize(
    "address, expected, status",
    [
        ("192.0.2.1", "192.0.2.1", IPStatus.KNOWN),
        ("2001:0db8:0000::1", "2001:db8::1", IPStatus.KNOWN),
        ("::ffff:192.0.2.1", "192.0.2.1", IPStatus.KNOWN),
        (None, None, IPStatus.MISSING),
        ("", None, IPStatus.MISSING),
        ("bad\r\nFORGED=1", None, IPStatus.INVALID),
        ("fe80::1%eth0", None, IPStatus.INVALID),
        (123, None, IPStatus.INVALID),
    ],
)
def test_address_comes_only_from_remote_addr(address, expected, status):
    request = RequestFactory().post(
        "/login/?password=QUERY_SECRET",
        {
            "password": "PASSWORD_SECRET",
            "cf-turnstile-response": "TOKEN_SECRET",
        },
        REMOTE_ADDR=address,
        HTTP_X_FORWARDED_FOR="198.51.100.1",
        HTTP_COOKIE="sessionid=COOKIE_SECRET",
    )
    event = append(request_context(request, login="unknown-login"))
    assert event.ip_address == expected
    assert event.ip_status == status
    assert event.actor_kind == "anonymous"
    assert event.identity_key == login_identity_key("unknown-login")
    assert event.actor_label == event.target_label == ""
    serialized = json.dumps(
        list(AuditEvent.objects.filter(pk=event.pk).values()), default=str
    )
    for secret in [
        "unknown-login",
        "PASSWORD_SECRET",
        "TOKEN_SECRET",
        "COOKIE_SECRET",
        "QUERY_SECRET",
        "FORGED",
        "198.51.100.1",
    ]:
        assert secret not in serialized


def test_actor_target_scope_and_clock_are_explicit(user_factory, clock):
    actor = user_factory("admin-like")
    target = user_factory("target")
    request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1")
    context = request_context(request, actor=actor, target=target, scope=Scope.RESET)
    event = append(context)
    assert (event.actor_id, event.actor_label) == (actor.pk, "admin-like")
    assert (event.target_id, event.target_label) == (target.pk, "target")
    assert event.identity_key == login_identity_key("target")
    assert event.occurred_at == clock.now()
    assert event.scope == "RESET"


def test_control_characters_are_removed_and_html_stays_plain_text(user_factory):
    actor = user_factory("ordinary")
    # Defensive handling of a malformed in-memory label without bypassing the
    # application's stricter validation when persisting real account names.
    actor.username = "<b>user</b>\r\n\t\x00\u2028\u202e"
    context = request_context(RequestFactory().get("/"), actor=actor)
    event = append(context)
    assert event.actor_label == "<b>user</b>"
    assert conditional_escape(event.actor_label) == "&lt;b&gt;user&lt;/b&gt;"
    assert event.description == "Logowanie: Nieprawidłowe poświadczenia"


@pytest.mark.parametrize(
    "metadata",
    [
        {"password": "NEVER_LOG_ME"},
        {"token": "NEVER_LOG_ME"},
        {"payload": {"secret": "NEVER_LOG_ME"}},
        {"description": "NEVER_LOG_ME\nFORGED"},
        ["NEVER_LOG_ME"],
        "NEVER_LOG_ME",
    ],
)
def test_unknown_metadata_is_rejected_without_echo(metadata):
    before = AuditEvent.objects.count()
    with pytest.raises(ValidationError) as error:
        append(metadata=metadata)
    assert "NEVER_LOG_ME" not in str(error.value)
    assert AuditEvent.objects.count() == before


@pytest.mark.parametrize(
    "action, metadata",
    [
        (
            Action.SETTINGS_CHANGED,
            {"changes": {"secret_key": {"before": "secret", "after": "other"}}},
        ),
        (
            Action.SETTINGS_CHANGED,
            {"changes": {"login_failure_limit": {"before": 5, "after": "secret"}}},
        ),
        (
            Action.SETTINGS_CHANGED,
            {"changes": {"ip_limit_enabled": {"before": False, "after": 1}}},
        ),
        (Action.ROLE_CHANGED, {"new_role": {"secret": "value"}}),
        (Action.JOURNAL_EXPORTED, {"count": True}),
        (Action.JOURNAL_VIEWED, {"from_date": "2026-02-30"}),
        (Action.ALERT, {"first_at": "2026-01-01T00:00:00"}),
        (Action.INTEGRITY_CHECKED, {"status": "raw secret"}),
    ],
)
def test_metadata_types_and_nested_allowlists(action, metadata):
    with pytest.raises(ValidationError):
        record_event(
            operator_context(),
            action,
            Result.FAILURE,
            Reason.VALIDATION_REJECTED,
            metadata=metadata,
        )


def test_allowlisted_nonsensitive_setting_diff():
    changes = {
        "login_failure_limit": {"before": 5, "after": 8},
        "ip_limit_enabled": {"before": False, "after": True},
    }
    event = record_event(
        operator_context(),
        Action.SETTINGS_CHANGED,
        Result.SUCCESS,
        Reason.ACCEPTED,
        metadata={"changes": changes},
    )
    event.refresh_from_db()
    assert event.metadata == {"changes": changes}


@pytest.mark.parametrize(
    "operation",
    [
        lambda event: event.save(),
        lambda event: event.delete(),
        lambda event: AuditEvent.objects.filter(pk=event.pk).update(
            reason=Reason.ACCEPTED
        ),
        lambda event: AuditEvent.objects.filter(pk=event.pk).delete(),
        lambda event: AuditEvent._base_manager.filter(pk=event.pk)._raw_delete(
            "default"
        ),
        lambda event: AuditEvent.objects.bulk_update([event], ["reason"]),
        lambda event: AuditEvent.objects.bulk_create(
            [event],
            update_conflicts=True,
            update_fields=["reason"],
            unique_fields=["id"],
        ),
        lambda event: AuditEvent.objects.update_or_create(
            pk=event.pk, defaults={"reason": Reason.ACCEPTED}
        ),
    ],
)
def test_orm_cannot_edit_or_delete_existing_events(operation):
    event = append()
    with pytest.raises(ImmutableAuditError):
        operation(event)
    event.refresh_from_db()
    assert event.reason == Reason.INVALID_CREDENTIALS


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditevent SET reason = 'accepted' WHERE id = %s",
        "DELETE FROM audit_auditevent WHERE id = %s",
    ],
)
def test_sql_guards_cannot_be_bypassed_by_raw_queries(sql):
    event = append()
    with pytest.raises(IntegrityError, match="audit_append_only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql, [event.pk])
    assert AuditEvent.objects.filter(pk=event.pk).exists()


def test_bulk_insertion_still_validates_metadata():
    prototype = append()
    prototype.pk = None
    prototype._state.adding = True
    prototype.metadata = {"password": "SECRET"}
    with pytest.raises(ValidationError):
        AuditEvent.objects.bulk_create([prototype])


def test_insert_or_replace_cannot_silently_replace_an_event():
    event = append()
    fields = AuditEvent._meta.concrete_fields
    columns = ", ".join(connection.ops.quote_name(field.column) for field in fields)
    with pytest.raises(IntegrityError, match="audit_append_only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                f"INSERT OR REPLACE INTO audit_auditevent ({columns}) SELECT {columns} FROM audit_auditevent WHERE id = %s",
                [event.pk],
            )
    event.refresh_from_db()
    assert event.reason == Reason.INVALID_CREDENTIALS


def test_success_and_domain_mutation_commit_together():
    policy = SecuritySettings.objects.get(pk=1)
    original = policy.login_failure_limit

    def change():
        policy.login_failure_limit += 1
        policy.save()
        return "completed"

    result = audited_operation(operator_context(), Action.SETTINGS_CHANGED, change)
    policy.refresh_from_db()
    assert result == "completed"
    assert policy.login_failure_limit == original + 1
    assert (
        AuditEvent.objects.filter(
            action=Action.SETTINGS_CHANGED, result=Result.SUCCESS
        ).count()
        == 1
    )


def test_expected_failure_rolls_back_mutation_then_records_one_failure():
    policy = SecuritySettings.objects.get(pk=1)
    before = policy.login_failure_limit

    def reject():
        policy.login_failure_limit = 12
        policy.save()
        raise ValidationError("Rejected domain action")

    with pytest.raises(ValidationError, match="Rejected domain action"):
        audited_operation(operator_context(), Action.SETTINGS_CHANGED, reject)
    policy.refresh_from_db()
    assert policy.login_failure_limit == before
    events = AuditEvent.objects.filter(action=Action.SETTINGS_CHANGED)
    assert events.count() == 1
    assert events.get().result == Result.FAILURE


def test_write_failure_rolls_back_domain_change_and_keeps_diagnostics_safe(caplog):
    policy = SecuritySettings.objects.get(pk=1)
    before = policy.login_failure_limit

    def change():
        policy.login_failure_limit = 11
        policy.save()

    with patch.object(
        AuditEvent,
        "save",
        side_effect=OperationalError("PASSWORD_SECRET COOKIE_SECRET"),
    ):
        with pytest.raises(AuditUnavailable) as error:
            audited_operation(operator_context(), Action.SETTINGS_CHANGED, change)
    policy.refresh_from_db()
    assert policy.login_failure_limit == before
    assert not AuditEvent.objects.filter(action=Action.SETTINGS_CHANGED).exists()
    assert "audit_write_failed" in caplog.text
    assert "PASSWORD_SECRET" not in caplog.text + str(error.value)
    assert "COOKIE_SECRET" not in caplog.text + str(error.value)


def test_outer_rollback_removes_both_domain_change_and_success():
    policy = SecuritySettings.objects.get(pk=1)
    before = policy.login_failure_limit
    with pytest.raises(RuntimeError), transaction.atomic():
        audited_operation(
            operator_context(),
            Action.SETTINGS_CHANGED,
            lambda: SecuritySettings.objects.filter(pk=1).update(
                login_failure_limit=10
            ),
        )
        raise RuntimeError("outer rollback")
    policy.refresh_from_db()
    assert policy.login_failure_limit == before
    assert not AuditEvent.objects.filter(action=Action.SETTINGS_CHANGED).exists()


def test_caller_cannot_supply_an_event_timestamp(clock):
    context = operator_context()
    moment = clock.now()
    event = append(context)
    clock.advance(timedelta(days=1))
    assert event.occurred_at == moment
    with pytest.raises(TypeError):
        append(context, occurred_at=datetime(2000, 1, 1, tzinfo=UTC))
