"""Schema contract and preservation of the existing application data."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.audit.catalog import Action, ActorKind, IPStatus, Reason, Result
from apps.audit.models import AuditEvent


def event_values(**overrides):
    return {
        "action": Action.LOGIN,
        "result": Result.FAILURE,
        "reason": Reason.INVALID_CREDENTIALS,
        "actor_kind": ActorKind.ANONYMOUS,
        "identity_key": "a" * 64,
        "ip_status": IPStatus.KNOWN,
        "ip_address": "127.0.0.1",
        **overrides,
    }


@pytest.mark.django_db
def test_event_identity_utc_and_description_survive_account_changes(user_factory):
    actor = user_factory("operator")
    target = user_factory("employee")
    moment = datetime(2026, 11, 30, 23, 45, tzinfo=timezone(timedelta(hours=2)))
    event = AuditEvent.objects.create(
        **event_values(
            action=Action.ACCOUNT_BLOCKED,
            result=Result.SUCCESS,
            reason=Reason.ACCEPTED,
            actor_kind=ActorKind.USER,
            actor_id=actor.pk,
            actor_label=actor.username,
            target_id=target.pk,
            target_label=target.username,
            occurred_at=moment,
        )
    )
    target.is_active = False
    target.deleted_at = moment
    target.save()
    actor.delete()
    event.refresh_from_db()
    assert event.occurred_at == datetime(2026, 11, 30, 21, 45, tzinfo=UTC)
    assert event.actor_label == "operator"
    assert event.target_label == "employee"
    assert event.description == "Blokada administracyjna konta: Operacja zatwierdzona"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"action": "arbitrary"},
        {"result": "maybe"},
        {"reason": "raw secret"},
        {"actor_kind": "other"},
        {"actor_kind": "user"},
        {"actor_kind": "system"},
        {"actor_id": 12},
        {"target_label": "orphan"},
        {"target_id": 12},
        {"identity_key": "not-a-digest"},
        {"ip_address": None},
        {"ip_status": "missing"},
        {"scope": "cookie-value"},
        {"occurred_at": datetime(2026, 1, 1)},
        {"metadata": ["anything"]},
    ],
)
def test_invalid_records_are_rejected(overrides):
    with pytest.raises(ValidationError):
        AuditEvent.objects.create(**event_values(**overrides))


@pytest.mark.django_db
def test_database_rejects_unknown_action_even_without_model_validation():
    event = AuditEvent.objects.create(**event_values())
    fields = [
        field for field in AuditEvent._meta.concrete_fields if not field.primary_key
    ]
    columns = ", ".join(connection.ops.quote_name(field.column) for field in fields)
    values = ", ".join(
        "'unknown'"
        if field.name == "action"
        else connection.ops.quote_name(field.column)
        for field in fields
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                f"INSERT INTO audit_auditevent ({columns}) SELECT {values} FROM audit_auditevent WHERE id = %s",
                [event.pk],
            )


@pytest.mark.django_db
def test_query_indexes_exist():
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(
            cursor, "audit_auditevent"
        )
    assert {
        "audit_time_id",
        "audit_actor_time",
        "audit_target_time",
        "audit_detection_time",
    } <= constraints.keys()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("with_existing_data", [False, True])
def test_audit_migrations_preserve_previous_modules(with_existing_data):
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    before = [(app, name) for app, name in latest if app != "audit"] + [("audit", None)]
    try:
        executor.migrate(before)
        historical = executor.loader.project_state(
            [node for node in before if node[1] is not None]
        ).apps
        snapshots = {}
        if with_existing_data:
            User = historical.get_model("accounts", "User")
            user = User.objects.create(
                username="existing",
                login_key="existing",
                role="READER",
                password="!unused",
                credential_mode="TEMPORARY",
            )
            Policy = historical.get_model("security", "SecuritySettings")
            Policy.objects.filter(pk=1).update(login_failure_limit=9)
            Event = historical.get_model("security", "SecurityEvent")
            event = Event.objects.create(category="canary_used", identity_key="b" * 64)
            historical.get_model("security", "CanarySignal").objects.create(
                event_id=event.pk, status="pending"
            )
            historical.get_model("security", "CanaryIdentity").objects.create(
                login_key="trap"
            )
            historical.get_model("documents", "Document").objects.create(
                title="Existing", body="Preserved", author_id=user.pk
            )
        for app, model in [
            ("accounts", "User"),
            ("security", "SecuritySettings"),
            ("security", "SecurityEvent"),
            ("security", "CanarySignal"),
            ("security", "CanaryIdentity"),
            ("documents", "Document"),
        ]:
            snapshots[(app, model)] = list(
                historical.get_model(app, model).objects.order_by("pk").values()
            )
        MigrationExecutor(connection).migrate(latest)
        for (app, model), rows in snapshots.items():
            assert (
                list(historical.get_model(app, model).objects.order_by("pk").values())
                == rows
            )
        starts = AuditEvent.objects.filter(action=Action.JOURNAL_STARTED)
        assert starts.count() == 1
        start = starts.get()
        assert start.reason == Reason.INITIALIZED
        assert start.actor_kind == ActorKind.SYSTEM
        assert start.ip_status == IPStatus.LOCAL
        assert AuditEvent.objects.count() == 1
    finally:
        MigrationExecutor(connection).migrate(latest)
