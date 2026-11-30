"""Resolve minimal identities from trusted domain/session state."""

from dataclasses import replace

from django.contrib.auth import get_user_model

from .catalog import Scope
from .recorder import operator_context, request_context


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
