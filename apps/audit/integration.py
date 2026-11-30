"""Resolve minimal identities from trusted domain/session state."""

from contextlib import contextmanager
from dataclasses import replace

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import CommandError

from .catalog import Action, Reason, Result, Scope
from .recorder import AuditUnavailable, operator_context, record_event, request_context


def session_scope(context):
    if not isinstance(context, dict):
        return Scope.NONE
    if context.get("scope") == "full":
        return Scope.FULL
    reason = context.get("reason")
    return (
        reason
        if isinstance(reason, str)
        and reason in {Scope.INITIAL, Scope.RESET, Scope.EXPIRED}
        else Scope.NONE
    )


def login_context(request, login):
    target = get_user_model().objects.filter(login_key=login.strip().casefold()).first()
    return request_context(request, target=target, login=login)


def domain_context(actor=None, *, target=None, context=None, scope=Scope.NONE):
    """Preserve HTTP origin while taking identity from the domain arguments."""
    from .recorder import _user_identity

    base = context if context is not None else operator_context()
    actor_id, actor_label = _user_identity(actor)
    target_id, target_label = _user_identity(target)
    from apps.security.login_keys import login_identity_key

    return replace(
        base,
        actor_kind="user" if actor_id else base.actor_kind,
        actor_id=actor_id if actor_id else base.actor_id,
        actor_label=actor_label if actor_id else base.actor_label,
        target_id=target_id,
        target_label=target_label,
        identity_key=login_identity_key(target.username)
        if target
        else base.identity_key,
        scope=scope or base.scope,
    )


def validation_reason(error):
    return (
        Reason.CONFLICT
        if getattr(error, "code", None) == "security_conflict"
        else Reason.VALIDATION_REJECTED
    )


def password_failure_reason(error):
    if getattr(error, "code", None) in {"security_conflict", "invalid_context"}:
        return Reason.CONFLICT
    if hasattr(error, "error_dict"):
        if "old_secret" in error.error_dict:
            return Reason.OLD_SECRET_INVALID
        if "confirmation" in error.error_dict:
            return Reason.FORM_INVALID
        if "new_secret" in error.error_dict:
            return Reason.POLICY_REJECTED
    return Reason.VALIDATION_REJECTED


@contextmanager
def audit_rejections(context, action, *, reason=validation_reason, metadata=None):
    """Use outside the domain transaction, never around expensive hashing locks."""
    try:
        yield
    except AuditUnavailable:
        raise
    except PermissionDenied as error:
        from .access import action_metadata

        record_event(
            context,
            Action.ACCESS_DENIED,
            Result.FAILURE,
            Reason.FORBIDDEN,
            metadata=action_metadata(action, context),
        )
        error.audit_recorded = True
        raise
    except ValidationError as error:
        try:
            record_event(
                context, action, Result.FAILURE, reason(error), metadata=metadata
            )
        except AuditUnavailable:
            if getattr(error, "code", None) != "security_conflict":
                raise
            # A locked database cannot record its own outage. Preserve the
            # established conflict result; the recorder emitted safe diagnostics.
        raise error


@contextmanager
def command_rejections(context, action):
    try:
        yield
    except AuditUnavailable:
        raise CommandError(
            "Nie można zapisać zdarzenia bezpieczeństwa. Ponów operację."
        ) from None
    except (CommandError, ValidationError) as error:
        try:
            record_event(context, action, Result.FAILURE, Reason.VALIDATION_REJECTED)
        except AuditUnavailable:
            raise CommandError(
                "Nie można zapisać zdarzenia bezpieczeństwa. Ponów operację."
            ) from None
        if isinstance(error, CommandError):
            raise
        raise CommandError("; ".join(error.messages)) from None
