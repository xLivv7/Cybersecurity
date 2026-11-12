"""Independent IP policy, private canonical identities and additive migration."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Value
from django.test import RequestFactory

from apps.security.login_keys import ip_identity_key, login_identity_key, request_ip_key
from apps.security.models import (
    CanaryIdentity,
    CanarySignal,
    IPAttemptState,
    SecurityEvent,
)
from apps.security.selectors import get_security_settings

pytestmark = pytest.mark.django_db


def test_defaults_are_opt_in_and_independent():
    policy = get_security_settings()
    assert policy.ip_limit_enabled is False
    assert policy.ip_failure_limit == 20
    assert policy.login_failure_limit == 5
    assert not IPAttemptState.objects.exists()


@pytest.mark.parametrize("value", [0, -1, 1.5, Decimal("1.5"), "1.5", True, None])
def test_invalid_ip_policy_never_overwrites_database(value):
    policy = get_security_settings()
    policy.ip_failure_limit = value
    with pytest.raises(ValidationError):
        policy.save()
    assert get_security_settings().ip_failure_limit == 20


@pytest.mark.parametrize("value", [0, -1, Value(1.5)])
def test_ip_threshold_database_constraint(value):
    from apps.security.models import SecuritySettings

    with transaction.atomic(), pytest.raises(IntegrityError):
        SecuritySettings.objects.update(ip_failure_limit=value)


def test_canonical_addresses_share_only_their_ip_counter():
    assert ip_identity_key("2001:db8::1") == ip_identity_key("2001:0db8:0:0:0:0:0:1")
    assert ip_identity_key("192.0.2.1") == ip_identity_key("::ffff:192.0.2.1")
    key = ip_identity_key("192.0.2.1")
    assert key != ip_identity_key("192.0.2.2")
    assert key != login_identity_key("192.0.2.1")
    assert "192.0.2.1" not in key and len(key) == 64
    IPAttemptState.objects.create(identity_key=key)
    with transaction.atomic(), pytest.raises(IntegrityError):
        IPAttemptState.objects.bulk_create([IPAttemptState(identity_key=key)])


@pytest.mark.parametrize(
    "address", [None, "", "not-an-ip", "127.0.0.1:8080", "fe80::1%eth0"]
)
def test_invalid_addresses_fail_closed(address):
    with pytest.raises(ValueError):
        ip_identity_key(address)
    request = RequestFactory().get("/login/", REMOTE_ADDR=address)
    assert request_ip_key(request) is None


def test_proxy_headers_do_not_change_identity():
    request = RequestFactory().get(
        "/login/", REMOTE_ADDR="192.0.2.1", HTTP_X_FORWARDED_FOR="192.0.2.2"
    )
    assert request_ip_key(request) == ip_identity_key("192.0.2.1")
    request.META["HTTP_X_FORWARDED_FOR"] = "192.0.2.3"
    request.META["HTTP_FORWARDED"] = "for=192.0.2.4"
    assert request_ip_key(request) == ip_identity_key("192.0.2.1")


@pytest.mark.usefixtures("captcha_success")
def test_admin_updates_ip_policy_and_other_roles_are_denied(
    admin_factory, user_factory, client
):
    from django.test import Client

    admin_factory(password="previous long passphrase", credential_mode="PERMANENT")
    client.post("/login/", {"login": "ADMIN", "password": "previous long passphrase"})
    data = {
        "password_max_age_days": "0",
        "idle_timeout_minutes": "15",
        "login_failure_limit": "5",
        "ip_failure_limit": "3",
        "ip_limit_enabled": "on",
    }
    assert client.post("/management/security/", data).status_code == 302
    policy = get_security_settings()
    assert policy.ip_limit_enabled and policy.ip_failure_limit == 3
    assert policy.login_failure_limit == 5
    for role in ["MANAGER", "EDITOR", "EMPLOYEE", "READER"]:
        user_factory(
            role,
            role=role,
            password="previous long passphrase",
            credential_mode="PERMANENT",
        )
        other = Client()
        other.post("/login/", {"login": role, "password": "previous long passphrase"})
        assert other.post("/management/security/", data).status_code == 403
    data["ip_failure_limit"] = "0"
    assert client.post("/management/security/", data).context["form"].errors
    assert get_security_settings().ip_failure_limit == 3
    csrf = Client(enforce_csrf_checks=True)
    csrf.cookies = client.cookies.copy()
    assert csrf.post("/management/security/", data).status_code == 403


@pytest.mark.django_db(transaction=True)
def test_migration_preserves_accounts_events_queue_and_existing_policy(user_factory):
    user = user_factory("migration-user")
    event = SecurityEvent.objects.create(
        category="canary_used", identity_key=login_identity_key("trap")
    )
    CanarySignal.objects.create(event=event)
    CanaryIdentity.objects.create(login_key="trap")
    models = [type(user), SecurityEvent, CanarySignal, CanaryIdentity]
    snapshots = [list(model.objects.values()) for model in models]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    old = [("security", "0006_canary_signals")]
    try:
        executor.migrate(old)
        Policy = executor.loader.project_state(old).apps.get_model(
            "security", "SecuritySettings"
        )
        Policy.objects.update_or_create(pk=1, defaults={"login_failure_limit": 7})
        previous = Policy.objects.values().get(pk=1)
        MigrationExecutor(connection).migrate(latest)
        policy = get_security_settings()
        assert not policy.ip_limit_enabled and policy.ip_failure_limit == 20
        for name, value in previous.items():
            assert getattr(policy, name) == value
        for model, before in zip(models, snapshots, strict=True):
            assert list(model.objects.values()) == before
        assert not IPAttemptState.objects.exists()
    finally:
        MigrationExecutor(connection).migrate(latest)
