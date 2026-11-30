"""HTTP audit outcomes including atomic grants and unconditional revocation."""

import json
from contextlib import nullcontext
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.sessions.models import Session
from django.db import OperationalError

from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.security.login_keys import login_identity_key
from apps.security.models import (
    CanaryIdentity,
    CanarySignal,
    SecurityEvent,
    TemporaryCredential,
)
from apps.security.selectors import get_security_settings
from apps.security.services import issue_temporary_credential
from apps.security.sessions import CONTEXT_KEY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
PASSWORD = "A long previous passphrase 123!"


def account(user_factory, clock, name="reader"):
    return user_factory(
        name,
        password=PASSWORD,
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )


def login(client, username="reader", password=PASSWORD, **extra):
    return client.post(
        "/login/",
        {"login": username, "password": password, **extra},
        REMOTE_ADDR="::ffff:192.0.2.12",
        HTTP_X_FORWARDED_FOR="203.0.113.4",
    )


def events(action):
    return AuditEvent.objects.filter(action=action).order_by("pk")


@pytest.mark.parametrize("mode", ["full", "INITIAL", "RESET", "EXPIRED"])
def test_success_records_exact_scope_and_identity(
    mode, user_factory, admin_factory, client, clock
):
    password = PASSWORD
    if mode == "INITIAL":
        user = admin_factory(password=PASSWORD)
    else:
        user = account(user_factory, clock)
        if mode == "RESET":
            password = issue_temporary_credential(user.pk).secret
        elif mode == "EXPIRED":
            policy = get_security_settings()
            policy.password_max_age_days = 1
            policy.save()
            clock.advance(timedelta(days=1))
    assert login(client, user.username, password).status_code == 302
    rows = events(Action.LOGIN if mode == "full" else Action.LIMITED_LOGIN)
    assert rows.count() == 1
    event = rows.get()
    assert event.result == Result.SUCCESS and event.reason == Reason.ACCEPTED
    assert event.actor_id == event.target_id == user.pk
    assert event.scope == mode
    assert event.ip_address == "192.0.2.12"
    assert not events(Action.LOGOUT).exists()
    assert not events(Action.SESSION_ENDED).exists()


@pytest.mark.parametrize("known", [False, True])
def test_failure_and_lock_are_distinct_without_duplicate_credentials(
    known, user_factory, clock, client
):
    user = account(user_factory, clock) if known else None
    policy = get_security_settings()
    policy.login_failure_limit = 2
    policy.save()
    for _ in range(2):
        assert login(client, password="BAD_SECRET").status_code == 200
    assert events(Action.LOGIN).count() == 2
    assert events(Action.ACCOUNT_LOCKED).count() == 1
    assert login(client).status_code == 200
    assert events(Action.LOGIN).count() == 2
    blocked = events(Action.LOGIN_BLOCKED).get()
    assert blocked.reason == Reason.ACCOUNT_LOCKED
    assert blocked.actor_id is None
    assert blocked.target_id == (user.pk if user else None)
    assert blocked.identity_key == login_identity_key("reader")
    serialized = json.dumps(list(AuditEvent.objects.values()), default=str)
    assert "BAD_SECRET" not in serialized
    if not known:
        assert "reader" not in serialized


@pytest.mark.parametrize(
    "gate, action",
    [
        ("honeypot", Action.HONEYPOT),
        ("captcha", Action.CAPTCHA_REJECTED),
        ("canary", Action.CANARY_USED),
    ],
)
def test_gates_are_not_credential_failures(gate, action, client):
    if gate == "canary":
        CanaryIdentity.objects.create(login_key="trap")
    data = (
        {"website": "HONEYPOT_SECRET"}
        if gate == "honeypot"
        else {"cf-turnstile-response": "INVALID_TOKEN"}
        if gate == "captcha"
        else {}
    )
    assert (
        login(
            client, username="trap" if gate == "canary" else "missing", **data
        ).status_code
        == 200
    )
    assert events(action).count() == 1
    assert not events(Action.LOGIN).exists()
    assert CanarySignal.objects.count() == (1 if gate == "canary" else 0)
    assert CONTEXT_KEY not in client.session


@pytest.mark.parametrize("mode", ["full", "RESET"])
def test_audit_failure_rolls_back_grant_and_credential_consumption(
    mode, user_factory, client, clock
):
    user = account(user_factory, clock)
    issued = issue_temporary_credential(user.pk) if mode == "RESET" else None
    before_sessions = set(Session.objects.values_list("session_key", flat=True))
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_FAILURE"),
    ):
        response = login(client, password=issued.secret if issued else PASSWORD)
    assert response.status_code == 200
    assert "PRIVATE_FAILURE" not in response.text
    assert CONTEXT_KEY not in client.session
    assert (
        not events(Action.LOGIN).exists() and not events(Action.LIMITED_LOGIN).exists()
    )
    if issued:
        assert (
            TemporaryCredential.objects.get(pk=issued.credential_id).consumed_at is None
        )
    # Any newly persisted session must be anonymous, never a rolled-back grant.
    for session in Session.objects.exclude(session_key__in=before_sessions):
        assert CONTEXT_KEY not in session.get_decoded()


def test_canary_audit_failure_does_not_leave_incident_or_outbox(client):
    CanaryIdentity.objects.create(login_key="trap")
    with patch(
        "apps.audit.recorder.ensure_schema", side_effect=OperationalError("private")
    ):
        assert login(client, username="trap").status_code == 503
    assert not CanarySignal.objects.exists()
    assert not SecurityEvent.objects.filter(category="canary_used").exists()
    assert CONTEXT_KEY not in client.session


@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("termination", ["logout", "idle", "revoked"])
def test_termination_is_once_and_revoke_survives_failed_audit(
    termination, failure, user_factory, clock, client
):
    user = account(user_factory, clock)
    login(client)
    key = client.session.session_key
    if termination == "idle":
        clock.advance(timedelta(minutes=15))
    elif termination == "revoked":
        user.session_version += 1
        user.save()
    target = "/logout/" if termination == "logout" else "/session/status/"
    with (
        patch(
            "apps.audit.recorder.ensure_schema", side_effect=OperationalError("private")
        )
        if failure
        else nullcontext()
    ):
        response = (
            client.post(target) if termination == "logout" else client.get(target)
        )
    assert response.status_code in (200, 302)
    assert CONTEXT_KEY not in client.session
    assert not Session.objects.filter(session_key=key).exists()
    action = Action.LOGOUT if termination == "logout" else Action.SESSION_ENDED
    assert events(action).count() == (0 if failure else 1)
    for _ in range(3):
        client.get("/session/status/")
    assert events(action).count() == (0 if failure else 1)
    if not failure:
        event = events(action).get()
        assert event.actor_id == user.pk
        assert (
            event.reason
            == {
                "logout": Reason.EXPLICIT_LOGOUT,
                "idle": Reason.IDLE_EXPIRED,
                "revoked": Reason.SESSION_REVOKED,
            }[termination]
        )


def test_password_expiry_transition_is_recorded_once(user_factory, clock, client):
    account(user_factory, clock)
    login(client)
    policy = get_security_settings()
    policy.password_max_age_days = 1
    policy.idle_timeout_minutes = 3000
    policy.save()
    clock.advance(timedelta(days=1))
    assert client.get("/").status_code == 302
    client.get("/password/required/")
    assert events(Action.LIMITED_LOGIN).count() == 1
    assert events(Action.LIMITED_LOGIN).get().scope == "EXPIRED"
    assert not events(Action.LOGOUT).exists()


def test_invalid_form_is_not_an_invalid_password(client):
    assert (
        client.post("/login/", {"login": "missing", "password": ""}).status_code == 200
    )
    assert events(Action.LOGIN).get().reason == Reason.FORM_INVALID


def test_ip_gate_records_ip_reason_without_an_extra_password_failure(client):
    policy = get_security_settings()
    policy.ip_limit_enabled = True
    policy.ip_failure_limit = 1
    policy.save()
    login(client, username="missing", password="bad")
    assert events(Action.IP_LOCKED).count() == 1
    login(client, username="another", password="bad")
    assert events(Action.LOGIN).count() == 1
    assert events(Action.LOGIN_BLOCKED).get().reason == Reason.IP_LOCKED


def test_expiry_transition_with_failed_audit_revokes_access(
    user_factory, clock, client
):
    account(user_factory, clock)
    login(client)
    key = client.session.session_key
    policy = get_security_settings()
    policy.password_max_age_days = 1
    policy.idle_timeout_minutes = 3000
    policy.save()
    clock.advance(timedelta(days=1))
    with patch(
        "apps.audit.recorder.ensure_schema", side_effect=OperationalError("private")
    ):
        assert client.get("/").status_code == 503
    assert CONTEXT_KEY not in client.session
    assert not Session.objects.filter(session_key=key).exists()
    assert not events(Action.LIMITED_LOGIN).exists()
