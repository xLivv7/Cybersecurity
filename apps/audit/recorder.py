"""Explicit audit context and atomic domain operations, without request payloads."""

import logging
from dataclasses import dataclass
from ipaddress import IPv6Address, ip_address

from django.core.exceptions import ValidationError
from django.db import DatabaseError, connections, transaction
from django.views.decorators.debug import sensitive_variables

from apps.security.login_keys import login_identity_key

from .catalog import ActorKind, IPStatus, Reason, Result, Scope
from .checks import ensure_schema
from .models import AuditEvent
from .validation import clean_label, invalid_payload

logger = logging.getLogger(__name__)


class AuditUnavailable(ValidationError):
    def __init__(self):
        super().__init__(
            "Nie można zapisać zdarzenia bezpieczeństwa. Ponów operację.",
            code="audit_unavailable",
        )


@dataclass(frozen=True)
class AuditContext:
    actor_kind: str = ActorKind.ANONYMOUS
    actor_id: int | None = None
    actor_label: str = ""
    target_id: int | None = None
    target_label: str = ""
    identity_key: str = ""
    ip_address: str | None = None
    ip_status: str = IPStatus.MISSING
    scope: str = Scope.NONE


def _user_identity(user):
    if user is None:
        return None, ""
    # Callers provide the resolved domain account, never a submitted login object.
    from apps.accounts.models import User

    if not isinstance(user, User) or user._state.adding or not user.pk:
        raise invalid_payload()
    label = clean_label(user.username)
    if not label:
        raise invalid_payload()
    return user.pk, label


def _address(request):
    raw = request.META.get("REMOTE_ADDR")
    if raw in (None, ""):
        return None, IPStatus.MISSING
    if not isinstance(raw, str) or "%" in raw:
        return None, IPStatus.INVALID
    try:
        parsed = ip_address(raw)
    except ValueError:
        return None, IPStatus.INVALID
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped:
        parsed = parsed.ipv4_mapped
    return str(parsed), IPStatus.KNOWN


@sensitive_variables()
def request_context(request, *, actor=None, target=None, login=None, scope=Scope.NONE):
    actor_id, actor_label = _user_identity(actor)
    target_id, target_label = _user_identity(target)
    address, status = _address(request)
    if login is None:
        login = (
            target.username
            if target is not None
            else actor.username
            if actor is not None
            else None
        )
    if login is not None and (not isinstance(login, str) or len(login) > 150):
        raise invalid_payload()
    return AuditContext(
        actor_kind=ActorKind.USER if actor_id else ActorKind.ANONYMOUS,
        actor_id=actor_id,
        actor_label=actor_label,
        target_id=target_id,
        target_label=target_label,
        identity_key=login_identity_key(login) if login is not None else "",
        ip_address=address,
        ip_status=status,
        scope=scope,
    )


def operator_context(*, target=None):
    target_id, target_label = _user_identity(target)
    return AuditContext(
        actor_kind=ActorKind.SYSTEM,
        actor_label="operator",
        target_id=target_id,
        target_label=target_label,
        identity_key=login_identity_key(target.username) if target else "",
        ip_status=IPStatus.LOCAL,
    )


@sensitive_variables()
def record_event(context, action, result, reason, *, metadata=None):
    from .checkpoints import maintenance_mode

    if maintenance_mode.get() == "verify" and action != "integrity_checked":
        raise invalid_payload()
    if not isinstance(context, AuditContext):
        raise invalid_payload()
    event = AuditEvent(
        action=action,
        result=result,
        reason=reason,
        actor_kind=context.actor_kind,
        actor_id=context.actor_id,
        actor_label=clean_label(context.actor_label),
        target_id=context.target_id,
        target_label=clean_label(context.target_label),
        identity_key=context.identity_key,
        ip_address=context.ip_address,
        ip_status=context.ip_status,
        scope=context.scope,
        metadata={} if metadata is None else metadata,
    )
    try:
        # A savepoint lets callers handle a storage failure without a broken transaction.
        with transaction.atomic():
            ensure_schema(connections["default"])
            from .checkpoints import require_writable

            require_writable()
            event.save(force_insert=True)
            from .detection import evaluate

            evaluate(event)
    except AuditUnavailable:
        raise
    except ValidationError:
        raise invalid_payload() from None
    except DatabaseError:
        # Never include submitted values, exception text or exc_info in diagnostics.
        logger.error("audit_write_failed")
        raise AuditUnavailable() from None
    return event


@sensitive_variables()
def audited_operation(
    context,
    action,
    operation,
    *,
    metadata=None,
    success_reason=Reason.ACCEPTED,
    failure_reason=Reason.VALIDATION_REJECTED,
):
    """Rollback a rejected operation, then retain one safe failure event.

    Callers must handle an expected ValidationError outside their domain savepoint.
    The SQLite backend coordinates the outer commit with durable checkpoints.
    """
    try:
        with transaction.atomic():
            value = operation()
            record_event(
                context, action, Result.SUCCESS, success_reason, metadata=metadata
            )
            return value
    except AuditUnavailable:
        raise
    except ValidationError:
        record_event(context, action, Result.FAILURE, failure_reason)
        raise
    except DatabaseError:
        logger.error("audit_operation_failed")
        raise AuditUnavailable() from None
