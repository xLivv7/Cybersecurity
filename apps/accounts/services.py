"""Account management checks the actor and updates session versions atomically."""

from dataclasses import replace

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.catalog import Action, Reason, Result
from apps.audit.integration import audit_rejections, domain_context
from apps.audit.recorder import record_event
from apps.security.login_keys import login_identity_key
from apps.security.services import (
    database_operation,
    issue_temporary_credential,
    prepare_temporary_credential,
)

from .models import User


def require_administrator(actor):
    if not User.objects.filter(
        pk=actor.pk,
        role=User.Role.ADMINISTRATOR,
        is_active=True,
        deleted_at__isnull=True,
        session_version=actor.session_version,
    ).exists():
        raise PermissionDenied


@database_operation
def _create_account(
    actor,
    *,
    username,
    first_name="",
    last_name="",
    role,
    _prepared=None,
    audit_context=None,
):
    require_administrator(actor)
    if role not in User.Role.values or role == User.Role.ADMINISTRATOR:
        raise ValidationError({"role": "Wybierz rolę biznesową."})
    prepared = _prepared if _prepared is not None else prepare_temporary_credential()
    with transaction.atomic():
        require_administrator(actor)
        user = User.objects.create_user(
            username=username,
            first_name=first_name,
            last_name=last_name,
            role=role,
        )
        issued = issue_temporary_credential(
            user.pk, _prepared=prepared, audit_context=audit_context
        )
        user.refresh_from_db()
        record_event(
            domain_context(actor, target=user, context=audit_context),
            Action.ACCOUNT_CREATED,
            Result.SUCCESS,
            Reason.ACCEPTED,
        )
    return user, issued


@database_operation
def _edit_account(actor, user_id, *, first_name, last_name, role, audit_context=None):
    with transaction.atomic():
        require_administrator(actor)
        user = User.objects.get(pk=user_id, deleted_at__isnull=True)
        previous_role = user.role
        changed_fields = [
            name
            for name, value in {
                "first_name": first_name,
                "last_name": last_name,
                "role": role,
            }.items()
            if getattr(user, name) != value
        ]
        if role != user.role:
            user.session_version += 1
        user.first_name, user.last_name, user.role = first_name, last_name, role
        user.save()
        context = domain_context(actor, target=user, context=audit_context)
        record_event(
            context,
            Action.ACCOUNT_EDITED,
            Result.SUCCESS,
            Reason.ACCEPTED,
            metadata={"fields": changed_fields},
        )
        if previous_role != role:
            record_event(
                context,
                Action.ROLE_CHANGED,
                Result.SUCCESS,
                Reason.ACCEPTED,
                metadata={"previous_role": previous_role, "new_role": role},
            )
        return user


@database_operation
def _account_action(actor, user_id, action, *, _prepared=None, audit_context=None):
    require_administrator(actor)
    prepared = (
        (_prepared if _prepared is not None else prepare_temporary_credential())
        if action == "reset"
        else None
    )
    with transaction.atomic():
        require_administrator(actor)
        user = User.objects.get(pk=user_id, deleted_at__isnull=True)
        if user.login_key == "admin":
            raise ValidationError("Ta operacja nie jest dostępna dla konta ADMIN.")
        if action == "reset":
            return issue_temporary_credential(
                user.pk, _prepared=prepared, audit_context=audit_context
            )
        if action == "block":
            user.is_active = False
        elif action == "unblock":
            user.is_active = True
        elif action == "delete":
            user.is_active = False
            user.deleted_at = timezone.now()
        else:
            raise ValidationError("Nieznana operacja.")
        user.session_version += 1
        user.save()
        record_event(
            domain_context(actor, target=user, context=audit_context),
            ACCOUNT_ACTIONS[action],
            Result.SUCCESS,
            Reason.ACCEPTED,
        )
        return None


ACCOUNT_ACTIONS = {
    "reset": Action.CREDENTIAL_ISSUED,
    "block": Action.ACCOUNT_BLOCKED,
    "unblock": Action.ACCOUNT_UNBLOCKED,
    "delete": Action.ACCOUNT_DELETED,
}


def create_account(
    actor,
    *,
    username,
    first_name="",
    last_name="",
    role,
    _prepared=None,
    audit_context=None,
):
    context = domain_context(actor, context=audit_context)
    if isinstance(username, str) and len(username) <= 150:
        context = replace(
            context, identity_key=login_identity_key(User.normalize_username(username))
        )
    with audit_rejections(context, Action.ACCOUNT_CREATED):
        return _create_account(
            actor,
            username=username,
            first_name=first_name,
            last_name=last_name,
            role=role,
            _prepared=_prepared,
            audit_context=context,
        )


def edit_account(actor, user_id, *, first_name, last_name, role, audit_context=None):
    target = User.objects.filter(pk=user_id).first()
    context = domain_context(actor, target=target, context=audit_context)
    action = (
        Action.ROLE_CHANGED
        if target is not None and target.role != role
        else Action.ACCOUNT_EDITED
    )
    metadata = {"previous_role": target.role} if action == Action.ROLE_CHANGED else None
    if metadata is not None and role in User.Role.values:
        metadata["new_role"] = role
    with audit_rejections(context, action, metadata=metadata):
        return _edit_account(
            actor,
            user_id,
            first_name=first_name,
            last_name=last_name,
            role=role,
            audit_context=context,
        )


def account_action(actor, user_id, action, *, _prepared=None, audit_context=None):
    target = User.objects.filter(pk=user_id).first()
    context = domain_context(actor, target=target, context=audit_context)
    with audit_rejections(context, ACCOUNT_ACTIONS.get(action, Action.ACCOUNT_EDITED)):
        return _account_action(
            actor, user_id, action, _prepared=_prepared, audit_context=context
        )
