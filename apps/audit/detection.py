"""Fixed rolling-window rules, using immutable results rather than gate counters."""

from datetime import UTC, timedelta

from django.db import connection
from django.db.models import Min

from .catalog import Action, ActorKind, Reason, Result
from .models import AuditEvent, DetectionRule, DetectionState, SecurityAlert


def rule_for(event):
    if (
        event.action == Action.LOGIN
        and event.result == Result.FAILURE
        and event.reason == Reason.INVALID_CREDENTIALS
        and event.identity_key
    ):
        return (
            DetectionRule.LOGIN_FAILURES,
            5,
            300,
            "login:" + event.identity_key,
            {
                "action": Action.LOGIN,
                "result": Result.FAILURE,
                "reason": Reason.INVALID_CREDENTIALS,
                "identity_key": event.identity_key,
            },
        )
    return None


def evaluate(event):
    rule = rule_for(event)
    if rule is None:
        return
    if not connection.in_atomic_block:
        raise RuntimeError("Detection requires the source transaction")
    name, threshold, seconds, subject, filters = rule
    state, _ = DetectionState.objects.select_for_update().get_or_create(
        rule=name, subject_key=subject
    )
    if event.pk <= state.last_event_id:
        return
    previous = AuditEvent.objects.filter(
        **filters,
        id__lt=event.pk,
        occurred_at__gt=event.occurred_at - timedelta(seconds=seconds),
        occurred_at__lte=event.occurred_at,
    )
    count = previous.count()
    if count < threshold:
        state.active = False
    if count + 1 >= threshold and not state.active:
        from .recorder import AuditContext, record_event

        first = (
            previous.aggregate(first=Min("occurred_at"))["first"] or event.occurred_at
        )
        metadata = {
            "rule": name,
            "count": count + 1,
            "window_seconds": seconds,
            "first_at": first.astimezone(UTC).isoformat(),
            "last_at": event.occurred_at.astimezone(UTC).isoformat(),
            "source_event_id": event.pk,
        }
        alert_event = record_event(
            AuditContext(
                actor_kind=ActorKind.SYSTEM,
                actor_label="detektor",
                target_id=event.target_id,
                target_label=event.target_label,
                identity_key=event.identity_key,
                ip_address=event.ip_address,
                ip_status=event.ip_status,
                scope=event.scope,
            ),
            Action.ALERT,
            Result.SUCCESS,
            Reason.THRESHOLD,
            metadata=metadata,
        )
        SecurityAlert.objects.create(
            rule=name,
            source_event=event,
            audit_event=alert_event,
            count=count + 1,
            window_seconds=seconds,
            first_at=first,
            last_at=event.occurred_at,
        )
        state.active = True
    state.last_event_id = event.pk
    state.save(update_fields=["active", "last_event_id"])
