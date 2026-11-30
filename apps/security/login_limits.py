"""Hash outside the write lock; decide limits and grant access atomically."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.accounts.backends import authenticate_login
from apps.audit.catalog import Action, Reason, Result
from apps.audit.integration import login_context
from apps.audit.recorder import record_event

from .constants import LOGIN_LOCK_SECONDS
from .login_keys import login_identity_key, request_ip_key
from .models import (
    IPAttemptState,
    LoginAttemptState,
    SecurityEvent,
    TemporaryCredential,
)
from .selectors import get_security_settings
from .services import (
    SecurityConflict,
    _account_state,
    _credential_state,
    database_operation,
)
from .sessions import start_session


@dataclass(frozen=True)
class LoginAttempt:
    context: dict | None = field(default=None, repr=False)
    blocked_until: datetime | None = None
    invalid_address: bool = False
    block_reason: str = ""


def get_login_block(login):
    """Read-only: checking the deadline never creates or renews state."""
    return (
        LoginAttemptState.objects.filter(
            identity_key=login_identity_key(login), blocked_until__gt=timezone.now()
        )
        .values_list("blocked_until", flat=True)
        .first()
    )


def get_login_gate(request, login):
    deadline = get_login_block(login)
    reason = Reason.ACCOUNT_LOCKED if deadline else ""
    if get_security_settings().ip_limit_enabled:
        key = request_ip_key(request)
        if key is None:
            return LoginAttempt(
                invalid_address=True, block_reason=Reason.INVALID_ADDRESS
            )
        ip_deadline = (
            IPAttemptState.objects.filter(
                identity_key=key, blocked_until__gt=timezone.now()
            )
            .values_list("blocked_until", flat=True)
            .first()
        )
        if ip_deadline is not None:
            if deadline is None or ip_deadline >= deadline:
                reason = Reason.IP_LOCKED
            deadline = max(deadline, ip_deadline) if deadline else ip_deadline
    return LoginAttempt(blocked_until=deadline, block_reason=reason)


@sensitive_variables()
def _snapshot(login):
    user = get_user_model().objects.filter(login_key=login.strip().casefold()).first()
    credential = None
    if user is not None and user.credential_mode == "TEMPORARY":
        credential = (
            TemporaryCredential.objects.select_related("user")
            .filter(user=user, credential_version=user.session_version)
            .first()
        )
    signature = (
        (user.pk, _account_state(user)) if user is not None else None,
        _credential_state(credential),
    )
    return signature, credential


def _event(category, key, request, login):
    SecurityEvent.objects.create(category=category, identity_key=key)
    action, result, reason = {
        SecurityEvent.Category.CREDENTIAL_FAILURE: (
            Action.LOGIN,
            Result.FAILURE,
            Reason.INVALID_CREDENTIALS,
        ),
        SecurityEvent.Category.ACCOUNT_LOCKED: (
            Action.ACCOUNT_LOCKED,
            Result.SUCCESS,
            Reason.ACCOUNT_LOCKED,
        ),
        SecurityEvent.Category.IP_LOCKED: (
            Action.IP_LOCKED,
            Result.SUCCESS,
            Reason.IP_LOCKED,
        ),
    }[category]
    record_event(login_context(request, login), action, result, reason)


def _lock(state, now, category, request, login):
    state.blocked_until = now + timedelta(seconds=LOGIN_LOCK_SECONDS)
    _event(category, state.identity_key, request, login)


def record_login_gate(request, login, gate):
    record_event(
        login_context(request, login),
        Action.LOGIN_BLOCKED,
        Result.FAILURE,
        gate.block_reason or Reason.ACCOUNT_LOCKED,
    )


@database_operation
@sensitive_variables()
def attempt_login(request, login, password):
    gate = get_login_gate(request, login)
    if gate.blocked_until is not None or gate.invalid_address:
        record_login_gate(request, login, gate)
        return gate
    signature, credential = _snapshot(login)
    result = authenticate_login(login, password)
    key = login_identity_key(login)
    with transaction.atomic():
        policy = get_security_settings()
        entries = []
        if policy.ip_limit_enabled:
            ip_key = request_ip_key(request)
            if ip_key is None:
                gate = LoginAttempt(
                    invalid_address=True, block_reason=Reason.INVALID_ADDRESS
                )
                record_login_gate(request, login, gate)
                return gate
            ip_state, _ = IPAttemptState.objects.select_for_update().get_or_create(
                identity_key=ip_key
            )
            entries.append(
                (ip_state, policy.ip_failure_limit, SecurityEvent.Category.IP_LOCKED)
            )
        state, _ = LoginAttemptState.objects.select_for_update().get_or_create(
            identity_key=key
        )
        entries.append(
            (state, policy.login_failure_limit, SecurityEvent.Category.ACCOUNT_LOCKED)
        )
        now = timezone.now()
        active = [
            item.blocked_until
            for item, _, _ in entries
            if item.blocked_until and item.blocked_until > now
        ]
        if active:
            reason = (
                Reason.IP_LOCKED
                if policy.ip_limit_enabled and ip_state.blocked_until == max(active)
                else Reason.ACCOUNT_LOCKED
            )
            gate = LoginAttempt(blocked_until=max(active), block_reason=reason)
            record_login_gate(request, login, gate)
            return gate
        lowered_threshold = False
        for item, limit, category in entries:
            if item.blocked_until is not None:
                item.blocked_until = None
                item.failure_count = 0
            # A lowered threshold takes effect before accepting another result.
            if item.failure_count >= limit:
                _lock(item, now, category, request, login)
                lowered_threshold = True
        if not any(item.blocked_until for item, _, _ in entries):
            if _snapshot(login)[0] != signature:
                raise SecurityConflict()
            if result is None:
                _event(SecurityEvent.Category.CREDENTIAL_FAILURE, key, request, login)
            for item, limit, category in entries:
                if result is None:
                    item.failure_count += 1
                elif item is state:
                    item.failure_count = 0
                if item.failure_count >= limit:
                    _lock(item, now, category, request, login)
        for item, _, _ in entries:
            item.version += 1
            item.save()
        deadlines = [item.blocked_until for item, _, _ in entries if item.blocked_until]
        if deadlines or result is None:
            if lowered_threshold:
                reason = (
                    Reason.IP_LOCKED
                    if policy.ip_limit_enabled
                    and ip_state.blocked_until == max(deadlines)
                    else Reason.ACCOUNT_LOCKED
                )
                gate = LoginAttempt(blocked_until=max(deadlines), block_reason=reason)
                record_login_gate(request, login, gate)
            return LoginAttempt(blocked_until=max(deadlines) if deadlines else None)
        context = start_session(
            request, result, password, _verified_credential=credential
        )
        return LoginAttempt(context=context)
