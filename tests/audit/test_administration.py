"""Administrative audit identifies actor and target without retaining secrets."""

import json
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError

from apps.accounts.models import User
from apps.accounts.services import create_account, edit_account
from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.security.models import CanaryIdentity, PasswordHistory, TemporaryCredential
from apps.security.selectors import get_security_settings
from apps.security.settings_views import SecuritySettingsForm

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
PASSWORD = "previous long passphrase"


@pytest.fixture
def administrator(admin_factory, client, clock):
    actor = admin_factory(password=PASSWORD, credential_mode="PERMANENT")
    assert (
        client.post("/login/", {"login": "ADMIN", "password": PASSWORD}).status_code
        == 302
    )
    return actor


def rows(action):
    return AuditEvent.objects.filter(action=action).order_by("pk")


def serialized():
    return json.dumps(list(AuditEvent.objects.values()), default=str)


def policy_values():
    policy = get_security_settings()
    return {name: getattr(policy, name) for name in SecuritySettingsForm.Meta.fields}


def test_create_has_actor_target_and_no_names_or_issued_secret(administrator, client):
    response = client.post(
        "/management/users/new/",
        {
            "username": "worker",
            "role": "EMPLOYEE",
            "first_name": "PRIVATE_FIRST_NAME",
            "last_name": "PRIVATE_LAST_NAME",
            "password": "INJECTED_SECRET",
        },
        REMOTE_ADDR="192.0.2.30",
    )
    assert response.status_code == 200
    target = User.objects.get(username="worker")
    for action in [Action.ACCOUNT_CREATED, Action.CREDENTIAL_ISSUED]:
        event = rows(action).get()
        assert (event.actor_id, event.target_id) == (administrator.pk, target.pk)
        assert event.result == Result.SUCCESS and event.ip_address == "192.0.2.30"
    for value in [
        "PRIVATE_FIRST_NAME",
        "PRIVATE_LAST_NAME",
        "INJECTED_SECRET",
        response.context["issued"].secret,
    ]:
        assert value not in serialized()


def test_account_and_role_changes_keep_minimal_identity_after_delete(
    administrator, user_factory, clock, client
):
    target = user_factory("worker")
    edit = f"/management/users/{target.pk}/edit/"
    assert (
        client.post(
            edit, {"first_name": "PRIVATE_NAME", "last_name": "", "role": "EMPLOYEE"}
        ).status_code
        == 302
    )
    role = rows(Action.ROLE_CHANGED).get()
    assert role.metadata == {"previous_role": "READER", "new_role": "EMPLOYEE"}
    assert rows(Action.ACCOUNT_EDITED).get().metadata == {
        "fields": ["first_name", "role"]
    }
    for operation, action in [
        ("block", Action.ACCOUNT_BLOCKED),
        ("unblock", Action.ACCOUNT_UNBLOCKED),
        ("delete", Action.ACCOUNT_DELETED),
    ]:
        assert (
            client.post(
                f"/management/users/{target.pk}/{operation}/", {"confirm": "on"}
            ).status_code
            == 302
        )
        event = rows(action).get()
        assert (event.actor_id, event.target_id) == (administrator.pk, target.pk)
        assert event.target_label == "worker"
    target.refresh_from_db()
    assert target.deleted_at == clock.now() and not target.is_active
    assert role.target_label == "worker" and "PRIVATE_NAME" not in serialized()


@pytest.mark.parametrize("role", ["ADMIN", "UNTRUSTED_ROLE\r\nFORGED"])
def test_rejected_role_is_audited_without_raw_value(administrator, user_factory, role):
    target = user_factory("worker")
    with pytest.raises(ValidationError):
        edit_account(administrator, target.pk, first_name="", last_name="", role=role)
    event = rows(Action.ROLE_CHANGED).get()
    assert event.result == Result.FAILURE
    assert event.metadata["previous_role"] == "READER"
    assert not rows(Action.ACCOUNT_EDITED).exists()
    target.refresh_from_db()
    assert target.role == "READER"
    assert "UNTRUSTED_ROLE" not in serialized()


@pytest.mark.parametrize(
    "operation, action",
    [
        ("create", Action.ACCOUNT_CREATED),
        ("edit", Action.ROLE_CHANGED),
        ("confirm", Action.ACCOUNT_BLOCKED),
        ("settings", Action.SETTINGS_CHANGED),
    ],
)
def test_rejected_forms_leave_one_safe_result(
    administrator, user_factory, client, operation, action
):
    target = user_factory("worker")
    path, data = {
        "create": (
            "/management/users/new/",
            {"username": "NEW_LOGIN", "role": "ADMIN"},
        ),
        "edit": (
            f"/management/users/{target.pk}/edit/",
            {"first_name": "", "last_name": "", "role": "ADMIN"},
        ),
        "confirm": (f"/management/users/{target.pk}/block/", {}),
        "settings": (
            "/management/security/",
            {"idle_timeout_minutes": "BAD_SETTING_SECRET"},
        ),
    }[operation]
    assert client.post(path, data).status_code == 200
    event = rows(action).get()
    assert event.result == Result.FAILURE and event.reason == Reason.FORM_INVALID
    assert "BAD_SETTING_SECRET" not in serialized()
    if operation == "create":
        assert "NEW_LOGIN" not in serialized()


@pytest.mark.parametrize("operation", ["create", "edit", "block", "reset", "settings"])
def test_audit_storage_failure_rolls_back_all_admin_mutations(
    administrator, user_factory, client, operation
):
    target = user_factory("worker")
    before = (
        list(User.objects.order_by("pk").values()),
        list(TemporaryCredential.objects.values()),
        list(PasswordHistory.objects.values()),
        policy_values(),
    )
    path, data = {
        "create": (
            "/management/users/new/",
            {"username": "new-worker", "role": "READER"},
        ),
        "edit": (
            f"/management/users/{target.pk}/edit/",
            {"first_name": "Changed", "last_name": "", "role": "EDITOR"},
        ),
        "block": (f"/management/users/{target.pk}/block/", {"confirm": "on"}),
        "reset": (f"/management/users/{target.pk}/reset/", {"confirm": "on"}),
        "settings": (
            "/management/security/",
            {**policy_values(), "login_failure_limit": 9},
        ),
    }[operation]
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_ERROR"),
    ):
        response = client.post(path, data)
    assert response.status_code == 200
    assert "PRIVATE_ERROR" not in response.text
    after = (
        list(User.objects.order_by("pk").values()),
        list(TemporaryCredential.objects.values()),
        list(PasswordHistory.objects.values()),
        policy_values(),
    )
    assert after == before
    assert not AuditEvent.objects.filter(
        action__in=[
            Action.ACCOUNT_CREATED,
            Action.ACCOUNT_EDITED,
            Action.ACCOUNT_BLOCKED,
            Action.ROLE_CHANGED,
            Action.SETTINGS_CHANGED,
            Action.CREDENTIAL_ISSUED,
        ]
    ).exists()


def test_settings_diff_is_whitelisted_and_uses_actual_saved_values(
    administrator, client
):
    data = {
        **policy_values(),
        "login_failure_limit": 8,
        "idle_timeout_minutes": 30,
        "TURNSTILE_SECRET_KEY": "INJECTED_PROVIDER_SECRET",
        "AUDIT_ENABLED": False,
    }
    assert client.post("/management/security/", data).status_code == 302
    event = rows(Action.SETTINGS_CHANGED).get()
    assert event.metadata == {
        "changes": {
            "login_failure_limit": {"before": 5, "after": 8},
            "idle_timeout_minutes": {"before": 15, "after": 30},
        }
    }
    assert "INJECTED_PROVIDER_SECRET" not in serialized()


def test_nonadmin_service_denial_is_recorded_once(user_factory):
    actor = user_factory("reader")
    with pytest.raises(PermissionDenied) as error:
        create_account(actor, username="forbidden-target", role="READER")
    assert error.value.audit_recorded is True
    assert rows(Action.ACCESS_DENIED).count() == 1
    assert not User.objects.filter(username="forbidden-target").exists()


def test_local_operator_commands_record_success_and_failure(monkeypatch):
    monkeypatch.setattr(
        "apps.accounts.management.commands.init_admin.getpass", lambda prompt: PASSWORD
    )
    call_command("init_admin", stdout=StringIO())
    user = User.objects.get(username="ADMIN")
    event = rows(Action.ADMIN_INITIALIZED).get()
    assert (event.actor_kind, event.target_id, event.ip_status) == (
        "system",
        user.pk,
        "local",
    )
    with pytest.raises(CommandError):
        call_command("init_admin", stdout=StringIO())
    assert rows(Action.ADMIN_INITIALIZED).count() == 2
    monkeypatch.setattr("builtins.input", lambda prompt: "ADMIN")
    output = StringIO()
    call_command("recover_admin", stdout=output)
    secret = output.getvalue().strip().split()[-1]
    assert rows(Action.ADMIN_RECOVERED).get().result == Result.SUCCESS
    assert rows(Action.CREDENTIAL_ISSUED).get().actor_kind == "system"
    call_command("register_canary", "operator-trap", stdout=StringIO())
    assert rows(Action.CANARY_REGISTERED).get().result == Result.SUCCESS
    assert "operator-trap" not in serialized()
    for value in [PASSWORD, secret, user.password]:
        assert value not in serialized()


@pytest.mark.parametrize("command", ["init_admin", "recover_admin", "register_canary"])
def test_command_audit_failure_cannot_mutate_state(command, admin_factory, monkeypatch):
    if command == "recover_admin":
        admin_factory()
        monkeypatch.setattr("builtins.input", lambda prompt: "ADMIN")
    monkeypatch.setattr(
        "apps.accounts.management.commands.init_admin.getpass", lambda prompt: PASSWORD
    )
    before = list(User.objects.order_by("pk").values())
    output = StringIO()
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_COMMAND_ERROR"),
    ):
        with pytest.raises(CommandError):
            call_command(
                command,
                *(["trap"] if command == "register_canary" else []),
                stdout=output,
            )
    assert list(User.objects.order_by("pk").values()) == before
    assert (
        not TemporaryCredential.objects.exists() and not CanaryIdentity.objects.exists()
    )
    assert "PRIVATE_COMMAND_ERROR" not in output.getvalue()
