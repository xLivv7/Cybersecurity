"""IP limits across accounts, policy changes, both deadlines and races."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event, current_thread
from unittest.mock import Mock

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connections
from django.test import Client

from apps.security import captcha, login_limits
from apps.security.login_keys import ip_identity_key, login_identity_key
from apps.security.models import IPAttemptState, LoginAttemptState
from apps.security.selectors import get_security_settings
from apps.security.sessions import CONTEXT_KEY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
PASSWORD = "previous long passphrase"
ADDRESS = "192.0.2.1"


def configure(limit=2, account_limit=5, enabled=True):
    policy = get_security_settings()
    policy.ip_limit_enabled = enabled
    policy.ip_failure_limit = limit
    policy.login_failure_limit = account_limit
    policy.save()


def post(client, login="reader", password="wrong", address=ADDRESS, **extra):
    return client.post(
        "/login/", {"login": login, "password": password}, REMOTE_ADDR=address, **extra
    )


def state(address=ADDRESS):
    return IPAttemptState.objects.get(identity_key=ip_identity_key(address))


def test_many_logins_and_spoofed_headers_share_limit(client, monkeypatch):
    configure()
    post(client, "first", HTTP_X_FORWARDED_FOR="203.0.113.1")
    response = post(client, "second", HTTP_X_FORWARDED_FOR="203.0.113.2")
    assert state().failure_count == 2 and response.context["login_block_seconds"] == 900
    assert set(LoginAttemptState.objects.values_list("failure_count", flat=True)) == {1}
    provider = Mock(side_effect=AssertionError("Blocked IP must precede CAPTCHA"))
    monkeypatch.setattr(captcha, "validate_request", provider)
    assert post(client, "third", HTTP_X_FORWARDED_FOR="203.0.113.3").status_code == 200
    provider.assert_not_called()
    assert LoginAttemptState.objects.count() == 2


def test_success_preserves_ip_failures_and_existing_session(user_factory, client):
    configure()
    user_factory("reader", password=PASSWORD, credential_mode="PERMANENT")
    post(client, "unknown")
    assert post(client, password=PASSWORD).status_code == 302
    assert state().failure_count == 1
    post(Client(), "second")
    assert state().blocked_until is not None
    assert client.get("/", REMOTE_ADDR=ADDRESS).status_code == 200
    assert post(Client(), password=PASSWORD).status_code == 200


@pytest.mark.parametrize("microseconds,allowed", [(-1, False), (0, True), (1, True)])
def test_exact_ip_boundary_and_no_extension(microseconds, allowed, client, clock):
    configure(limit=1)
    post(client, "first")
    previous = state()
    clock.advance(timedelta(seconds=900, microseconds=microseconds))
    post(client, "second")
    if allowed:
        assert LoginAttemptState.objects.count() == 2
        assert state().blocked_until > previous.blocked_until
        assert state().failure_count == 1
    else:
        assert LoginAttemptState.objects.count() == 1
        assert state().blocked_until == previous.blocked_until
        assert state().updated_at == previous.updated_at


def test_later_of_account_and_ip_deadlines_is_shown(client, clock):
    configure()
    IPAttemptState.objects.create(
        identity_key=ip_identity_key(ADDRESS),
        failure_count=2,
        blocked_until=clock.now() + timedelta(seconds=600),
    )
    LoginAttemptState.objects.create(
        identity_key=login_identity_key("reader"),
        failure_count=5,
        blocked_until=clock.now() + timedelta(seconds=300),
    )
    assert post(client).context["login_block_seconds"] == 600
    LoginAttemptState.objects.filter(identity_key=login_identity_key("reader")).update(
        blocked_until=clock.now() + timedelta(seconds=800)
    )
    assert post(client).context["login_block_seconds"] == 800


def test_distinct_addresses_and_equivalent_ipv6(client):
    configure()
    post(client, "a", address="::ffff:192.0.2.1")
    post(client, "b", address=ADDRESS)
    assert IPAttemptState.objects.count() == 1 and state().blocked_until is not None
    post(client, "c", address="192.0.2.2")
    assert state("192.0.2.2").failure_count == 1
    post(client, "d", address="2001:0db8:0:0:0:0:0:1")
    post(client, "e", address="2001:db8::1")
    assert state("2001:db8::1").failure_count == 2


@pytest.mark.parametrize("address", [None, "", "not-an-address"])
def test_invalid_address_is_rejected_before_captcha(address, client, monkeypatch):
    configure()
    provider = Mock()
    monkeypatch.setattr(captcha, "validate_request", provider)
    assert post(client, address=address).status_code == 200
    provider.assert_not_called()
    assert not IPAttemptState.objects.exists()
    assert not LoginAttemptState.objects.exists()


def test_toggle_and_lower_threshold_preserve_deadline(client):
    configure()
    post(client, "a")
    configure(limit=1)
    assert post(client, "b").context["login_block_seconds"] == 900
    deadline = state().blocked_until
    configure(limit=1, enabled=False)
    post(client, "c")
    assert LoginAttemptState.objects.filter(
        identity_key=login_identity_key("c")
    ).exists()
    assert state().failure_count == 1 and state().blocked_until == deadline
    configure(limit=20)
    assert post(client, "d").context["login_block_seconds"] > 0
    assert state().blocked_until == deadline


def test_captcha_and_honeypot_do_not_increment_ip_counter(client, monkeypatch):
    configure()
    monkeypatch.setattr(captcha, "validate_request", lambda *args: False)
    post(client)
    client.post(
        "/login/",
        {"login": "reader", "password": "wrong", "website": "bot"},
        REMOTE_ADDR=ADDRESS,
    )
    assert not IPAttemptState.objects.exists()
    assert not LoginAttemptState.objects.exists()


def test_canary_precedes_ip_block(client):
    configure(limit=1)
    post(client, "a")
    call_command("register_canary", "trap")
    post(client, "trap")
    from apps.security.models import CanarySignal

    assert CanarySignal.objects.count() == 1
    assert state().failure_count == 1


def thread_post(login, password="wrong"):
    try:
        response = post(Client(), login, password)
        return CONTEXT_KEY in response.wsgi_request.session
    finally:
        connections.close_all()


@pytest.mark.django_db(transaction=True)
def test_concurrent_different_logins_do_not_lose_ip_increment(
    file_database, monkeypatch
):
    configure(limit=3)
    barrier = Barrier(2)
    original = login_limits.authenticate_login

    def together(*args):
        result = original(*args)
        barrier.wait(timeout=15)
        return result

    monkeypatch.setattr(login_limits, "authenticate_login", together)
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(thread_post, ["a", "b"])) == [False, False]
    assert state().failure_count == 2
    assert LoginAttemptState.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_ip_block_wins_against_inflight_correct_login(file_database, monkeypatch):
    configure(limit=1)
    get_user_model().objects.create_user(
        "reader", password=PASSWORD, credential_mode="PERMANENT"
    )
    checked, release = Event(), Event()
    original = login_limits.authenticate_login

    def wait(*args):
        result = original(*args)
        if current_thread().name.startswith("correct"):
            checked.set()
            assert release.wait(timeout=20)
        return result

    monkeypatch.setattr(login_limits, "authenticate_login", wait)
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="correct") as executor:
        future = executor.submit(thread_post, "reader", PASSWORD)
        try:
            assert checked.wait(timeout=20)
            post(Client(), "different-login")
        finally:
            release.set()
        assert future.result(timeout=30) is False
    assert state().failure_count == 1
