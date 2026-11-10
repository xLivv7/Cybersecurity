import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.accounts.backends import LOGIN_ERROR
from apps.security import captcha
from apps.security.login_keys import login_identity_key
from apps.security.models import CanarySignal, LoginAttemptState, SecurityEvent
from apps.security.sessions import CONTEXT_KEY

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "password,website",
    [
        ("arbitrary", ""),
        ("", ""),
        ("another", "filled-honeypot"),
    ],
)
def test_canary_attempt_queues_before_other_gates(
    client, monkeypatch, password, website
):
    call_command("register_canary", "Trap")
    identity = login_identity_key("trap")
    LoginAttemptState.objects.create(
        identity_key=identity,
        failure_count=5,
        blocked_until=timezone.now() + timezone.timedelta(minutes=1),
    )

    def unexpected(*args):
        pytest.fail("canary must precede CAPTCHA")

    monkeypatch.setattr(captcha, "validate_request", unexpected)
    response = client.post(
        "/login/", {"login": " TRAP ", "password": password, "website": website}
    )
    assert response.status_code == 200
    assert LOGIN_ERROR in response.text
    assert CONTEXT_KEY not in client.session
    event = SecurityEvent.objects.get()
    assert (event.category, event.identity_key) == ("canary_used", identity)
    assert CanarySignal.objects.get().event_id == event.pk
    assert LoginAttemptState.objects.get().failure_count == 5


def test_csrf_rejects_before_recording_canary():
    call_command("register_canary", "trap")
    client = Client(enforce_csrf_checks=True)
    assert (
        client.post("/login/", {"login": "trap", "password": "test"}).status_code == 403
    )
    assert not SecurityEvent.objects.exists()
    assert not CanarySignal.objects.exists()
