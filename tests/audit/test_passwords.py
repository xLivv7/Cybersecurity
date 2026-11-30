"""One audit result per change attempt, across all credential contexts."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.db import OperationalError
from django.test import Client

from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.audit.recorder import AuditUnavailable
from apps.security.models import PasswordHistory, TemporaryCredential
from apps.security.selectors import get_security_settings
from apps.security.services import issue_temporary_credential
from apps.security.sessions import CONTEXT_KEY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
OLD = "previous long password 123!"
NEW = "a completely different new passphrase 987!"


@pytest.fixture(params=["full", "INITIAL", "RESET", "EXPIRED"])
def scenario(request, user_factory, admin_factory, clock, client):
    mode = request.param
    user = (
        admin_factory(password=OLD)
        if mode == "INITIAL"
        else user_factory(
            "reader",
            password=OLD,
            credential_mode="PERMANENT",
            password_changed_at=clock.now(),
        )
    )
    secret = OLD
    if mode == "RESET":
        secret = issue_temporary_credential(user.pk).secret
    elif mode == "EXPIRED":
        policy = get_security_settings()
        policy.password_max_age_days = 1
        policy.save()
        clock.advance(timedelta(days=1))
    assert (
        client.post("/login/", {"login": user.username, "password": secret}).status_code
        == 302
    )
    user.refresh_from_db()
    return (
        user,
        secret,
        "/password/change/" if mode == "full" else "/password/required/",
        mode,
    )


def snapshot(user):
    return (
        type(user).objects.values().get(pk=user.pk),
        list(PasswordHistory.objects.filter(user=user).values()),
        list(TemporaryCredential.objects.filter(user=user).values()),
    )


def submit(client, path, secret, **overrides):
    return client.post(
        path,
        {"old_secret": secret, "new_secret": NEW, "confirmation": NEW, **overrides},
        REMOTE_ADDR="192.0.2.20",
    )


def changes():
    return AuditEvent.objects.filter(action=Action.PASSWORD_CHANGE)


@pytest.mark.parametrize(
    "fault, reason",
    [
        ("field", Reason.FORM_INVALID),
        ("old", Reason.OLD_SECRET_INVALID),
        ("policy", Reason.POLICY_REJECTED),
        ("confirmation", Reason.FORM_INVALID),
        ("captcha", Reason.CAPTCHA_INVALID),
    ],
)
def test_one_rejected_change_preserves_all_credential_state(
    scenario, client, fault, reason
):
    user, secret, path, mode = scenario
    before = snapshot(user)
    overrides = {
        "field": {"new_secret": ""},
        "old": {"old_secret": "WRONG_OLD_SECRET"},
        "policy": {"new_secret": "short", "confirmation": "short"},
        "confirmation": {"confirmation": "MISMATCH_SECRET"},
        "captcha": {"cf-turnstile-response": "BAD_TOKEN_SECRET"},
    }[fault]
    assert submit(client, path, secret, **overrides).status_code == 200
    assert snapshot(user) == before
    assert changes().count() == 1
    event = changes().get()
    assert (event.result, event.reason, event.scope) == (Result.FAILURE, reason, mode)
    assert event.actor_id == event.target_id == user.pk
    assert event.ip_address == "192.0.2.20"
    serialized = json.dumps(list(AuditEvent.objects.values()), default=str)
    for value in [
        secret,
        NEW,
        user.password,
        "WRONG_OLD_SECRET",
        "MISMATCH_SECRET",
        "BAD_TOKEN_SECRET",
    ]:
        assert value not in serialized


def test_success_is_atomic_and_requires_login_again(scenario, client):
    user, secret, path, mode = scenario
    version = user.session_version
    assert submit(client, path, secret).url == "/login/?changed=1"
    event = changes().get()
    assert (event.result, event.reason, event.scope) == (
        Result.SUCCESS,
        Reason.ACCEPTED,
        mode,
    )
    assert CONTEXT_KEY not in client.session
    user.refresh_from_db()
    assert user.session_version == version + 1
    assert user.check_password(NEW)


def test_provider_outage_has_a_non_user_failure_reason(scenario, client):
    user, secret, path, mode = scenario
    before = snapshot(user)
    with patch(
        "apps.security.captcha._siteverify",
        side_effect=TimeoutError("PRIVATE_PROVIDER_DETAIL"),
    ):
        response = submit(client, path, secret)
    assert response.status_code == 200
    assert snapshot(user) == before
    assert changes().get().reason == Reason.CAPTCHA_UNAVAILABLE
    assert changes().count() == 1
    assert "PRIVATE_PROVIDER_DETAIL" not in response.text


def test_missing_provider_configuration_is_not_a_user_error(scenario, client, settings):
    user, secret, path, mode = scenario
    before = snapshot(user)
    settings.TURNSTILE_SECRET_KEY = ""
    assert (
        submit(client, path, secret, **{"cf-turnstile-response": ""}).status_code == 200
    )
    assert changes().get().reason == Reason.CAPTCHA_UNAVAILABLE
    assert snapshot(user) == before


def test_failed_audit_cannot_change_password_or_claim_success(scenario, client):
    user, secret, path, mode = scenario
    before = snapshot(user)
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_DB_DETAIL"),
    ):
        response = submit(client, path, secret)
    assert response.status_code == 200
    assert snapshot(user) == before
    assert not changes().exists()
    assert "PRIVATE_DB_DETAIL" not in response.text


def test_get_and_rejected_csrf_do_not_count_as_changes(scenario, client):
    user, secret, path, mode = scenario
    assert client.get(path).status_code == 200
    protected = Client(enforce_csrf_checks=True)
    protected.cookies = client.cookies
    assert (
        protected.post(
            path, {"old_secret": secret, "new_secret": NEW, "confirmation": NEW}
        ).status_code
        == 403
    )
    assert not changes().exists()


def test_credential_issuance_failure_restores_old_generation(user_factory, clock):
    user = user_factory("user", password=OLD, credential_mode="PERMANENT")
    issue_temporary_credential(user.pk)
    before = snapshot(user)
    count = AuditEvent.objects.filter(action=Action.CREDENTIAL_ISSUED).count()
    with patch(
        "apps.audit.recorder.ensure_schema", side_effect=OperationalError("private")
    ):
        with pytest.raises(AuditUnavailable):
            issue_temporary_credential(user.pk)
    assert snapshot(user) == before
    assert AuditEvent.objects.filter(action=Action.CREDENTIAL_ISSUED).count() == count


def test_issuance_validation_failure_has_a_safe_operator_entry(user_factory, clock):
    user = user_factory("deleted")
    user.is_active = False
    user.deleted_at = clock.now()
    user.save()
    with pytest.raises(ValidationError):
        issue_temporary_credential(user.pk)
    event = AuditEvent.objects.get(action=Action.CREDENTIAL_ISSUED)
    assert event.actor_kind == "system" and event.target_id == user.pk
    assert event.ip_status == "local" and event.ip_address is None
    assert event.result == Result.FAILURE
