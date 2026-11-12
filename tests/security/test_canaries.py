from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.db.models import QuerySet

from apps.security import canaries
from apps.security.login_keys import login_identity_key
from apps.security.models import CanaryIdentity, CanarySignal, SecurityEvent

pytestmark = pytest.mark.django_db


def test_registry_reserves_normalized_login_and_rejects_collisions(user_factory):
    user_factory("existing")
    for login in (" ADMIN ", " EXISTING "):
        with pytest.raises(CommandError):
            call_command("register_canary", login)
    for login in (" Trap ", "TRAP"):
        call_command("register_canary", login)
    assert list(CanaryIdentity.objects.values_list("login_key", flat=True)) == ["trap"]
    users = get_user_model().objects
    with pytest.raises(ValidationError):
        users.create_user("TRAP")
    with pytest.raises(ValidationError):
        users.bulk_create([get_user_model()(username="trap")])
    assert not users.filter(login_key="trap").exists()


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://tokens.example/secret",
        "https://other.example/secret",
        "https://tokens.example:8443/secret",
        "https://u@tokens.example/secret",
    ],
)
def test_invalid_endpoint_keeps_pending_signal(url, settings):
    signal = make_signal()
    settings.CANARY_HTTP_TOKEN_URL = url
    settings.CANARY_ALLOWED_HOSTS = ["tokens.example"]
    with pytest.raises(CommandError, match="konfiguracji"):
        call_command("deliver_canary_signals")
    signal.refresh_from_db()
    assert (signal.status, signal.attempts) == ("pending", 0)


def make_signal():
    event = SecurityEvent.objects.create(
        category=SecurityEvent.Category.CANARY_USED,
        identity_key=login_identity_key("trap"),
    )
    return CanarySignal.objects.create(event=event)


def test_timeout_then_success_without_disclosing_url(settings, monkeypatch):
    signal = make_signal()
    settings.CANARY_HTTP_TOKEN_URL = "https://tokens.example/private-path"
    settings.CANARY_ALLOWED_HOSTS = ["tokens.example"]
    output = StringIO()

    def timeout(url):
        raise TimeoutError(url)

    monkeypatch.setattr(canaries, "_send", timeout)
    call_command("deliver_canary_signals", stdout=output)
    signal.refresh_from_db()
    assert (signal.status, signal.attempts) == ("error", 1)
    call_command("deliver_canary_signals", stdout=output)
    signal.refresh_from_db()
    assert signal.attempts == 1
    CanarySignal.objects.filter(pk=signal.pk).update(retry_at=signal.event.created_at)
    monkeypatch.setattr(canaries, "_send", lambda url: True)
    call_command("deliver_canary_signals", stdout=output)
    signal.refresh_from_db()
    assert (signal.status, signal.attempts) == ("sent", 2)
    assert SecurityEvent.objects.filter(pk=signal.event_id).exists()
    assert "private-path" not in output.getvalue()


def test_exhausted_attempts_are_not_retried(monkeypatch):
    signal = make_signal()
    CanarySignal.objects.filter(pk=signal.pk).update(status="error", attempts=3)

    def unexpected(url):
        pytest.fail("exhausted signals must not be delivered again")

    monkeypatch.setattr(canaries, "_send", unexpected)
    assert canaries.deliver_signals("https://tokens.example/unused", 10) == (0, 0)


@pytest.mark.django_db(transaction=True)
def test_concurrent_workers_claim_one_signal_and_send_outside_transaction(
    file_database, monkeypatch
):
    signal = make_signal()
    barrier = Barrier(2)
    original = QuerySet.values_list
    deliveries = []

    def same_snapshot(queryset, *fields, **kwargs):
        result = original(queryset, *fields, **kwargs)
        if queryset.model is CanarySignal and fields == ("pk", "attempts"):
            candidates = list(result)
            barrier.wait(timeout=15)
            return candidates
        return result

    def send(url):
        assert not connections["default"].in_atomic_block
        deliveries.append(True)
        return True

    def worker():
        try:
            return canaries.deliver_signals("https://tokens.example/test", 10)
        finally:
            connections.close_all()

    monkeypatch.setattr(QuerySet, "values_list", same_snapshot)
    monkeypatch.setattr(canaries, "_send", send)
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: worker(), range(2)))
    assert sorted(results) == [(0, 0), (1, 0)]
    assert len(deliveries) == 1
    signal.refresh_from_db()
    assert (signal.status, signal.attempts) == ("sent", 1)
