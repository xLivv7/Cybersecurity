"""Retention never drops pending/error incidents or live protection state."""

from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command

from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.audit.recorder import operator_context, record_event
from apps.security.models import (
    CanarySignal,
    CaptchaRedemption,
    IPAttemptState,
    LoginAttemptState,
    SecurityEvent,
)


@pytest.mark.django_db
@pytest.mark.parametrize("execute", [False, True])
def test_retention_boundary_preview_and_preservation(
    clock, execute, tmp_path, settings
):
    now = clock.now()
    # Only the controlled clock creates an old audit row; the recorder never
    # accepts a caller-supplied timestamp.
    clock.set(now - timedelta(days=30))
    audit = record_event(
        operator_context(), Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS
    )
    clock.set(now)
    audit_before = list(AuditEvent.objects.order_by("pk").values())
    settings.AUDIT_INTEGRITY_DIR = tmp_path / "audit-integrity"
    settings.AUDIT_INTEGRITY_DIR.mkdir(exist_ok=True)
    checksum = settings.AUDIT_INTEGRITY_DIR / "sentinel.sha256.json"
    checksum.write_bytes(b"untouched-checkpoint")
    old = now - timedelta(days=7, microseconds=1)
    boundary = now - timedelta(days=7)
    events = [
        SecurityEvent.objects.create(
            category="canary_used", identity_key="a" * 64, created_at=when
        )
        for when in (old, old, old, old, boundary, now)
    ]
    for event, status in zip(events[1:4], ["sent", "pending", "error"]):
        CanarySignal.objects.create(event=event, status=status)
    for i, delta in enumerate([-1, 0, 1]):
        CaptchaRedemption.objects.create(
            token_digest=str(i) * 64,
            expires_at=now + timedelta(microseconds=delta),
        )
    for model in (LoginAttemptState, IPAttemptState):
        model.objects.create(identity_key="b" * 64, failure_count=1)
    output = StringIO()
    call_command("purge_security_events", execute=execute, stdout=output)
    assert "zdarzenia=2, CAPTCHA=2" in output.getvalue()
    assert SecurityEvent.objects.count() == (4 if execute else 6)
    assert CaptchaRedemption.objects.count() == (1 if execute else 3)
    assert CanarySignal.objects.count() == (2 if execute else 3)
    assert SecurityEvent.objects.filter(pk__in=[e.pk for e in events[2:]]).count() == 4
    assert LoginAttemptState.objects.get().failure_count == 1
    assert IPAttemptState.objects.get().failure_count == 1
    assert list(AuditEvent.objects.order_by("pk").values()) == audit_before
    assert AuditEvent.objects.filter(pk=audit.pk).exists()
    assert checksum.read_bytes() == b"untouched-checkpoint"
