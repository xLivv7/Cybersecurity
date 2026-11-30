"""Bounded access-denial metadata, never a URL, query string or document body."""

from contextlib import contextmanager

from django.core.exceptions import PermissionDenied

from .catalog import Action, Operation, Reason, Resource, Result
from .recorder import record_event, request_context

VIEWS = {
    "home": (Resource.DASHBOARD, Operation.VIEW),
    "accounts:list": (Resource.ACCOUNTS, Operation.LIST),
    "accounts:create": (Resource.ACCOUNTS, Operation.CREATE),
    "accounts:edit": (Resource.ACCOUNTS, Operation.EDIT),
    "security:settings": (Resource.SETTINGS, Operation.EDIT),
    "security:password_change": (Resource.PASSWORD, Operation.CHANGE),
    "security:password_required": (Resource.PASSWORD, Operation.CHANGE),
    "documents:list": (Resource.DOCUMENTS, Operation.LIST),
    "documents:create": (Resource.DOCUMENTS, Operation.CREATE),
    "documents:detail": (Resource.DOCUMENTS, Operation.VIEW),
    "documents:edit": (Resource.DOCUMENTS, Operation.EDIT),
    "audit:list": (Resource.AUDIT, Operation.LIST),
    "audit:alerts": (Resource.AUDIT, Operation.LIST),
    "audit:export": (Resource.AUDIT, Operation.EXPORT),
    "audit:verify": (Resource.AUDIT, Operation.VERIFY),
}
ACTION_ACCESS = {
    Action.ACCOUNT_CREATED: (Resource.ACCOUNTS, Operation.CREATE),
    Action.ACCOUNT_EDITED: (Resource.ACCOUNTS, Operation.EDIT),
    Action.ROLE_CHANGED: (Resource.ACCOUNTS, Operation.EDIT),
    Action.ACCOUNT_BLOCKED: (Resource.ACCOUNTS, Operation.BLOCK),
    Action.ACCOUNT_UNBLOCKED: (Resource.ACCOUNTS, Operation.UNBLOCK),
    Action.ACCOUNT_DELETED: (Resource.ACCOUNTS, Operation.DELETE),
    Action.CREDENTIAL_ISSUED: (Resource.ACCOUNTS, Operation.RESET),
    Action.SETTINGS_CHANGED: (Resource.SETTINGS, Operation.EDIT),
}


def metadata(resource, operation, resource_id=None):
    fields = {
        "resource": resource,
        "operation": operation if operation in Operation.values else Operation.ACCESS,
    }
    if type(resource_id) is int and 0 < resource_id <= 2**63 - 1:
        fields["resource_id"] = resource_id
    return fields


def action_metadata(action, context):
    resource, operation = ACTION_ACCESS.get(
        action, (Resource.SESSION, Operation.ACCESS)
    )
    return metadata(
        resource,
        operation,
        context.target_id if resource == Resource.ACCOUNTS else None,
    )


def view_metadata(request):
    match = getattr(request, "resolver_match", None)
    if match is None:
        return None
    item = VIEWS.get(match.view_name)
    if match.view_name == "accounts:action":
        operation = match.kwargs.get("action")
        if operation not in {"block", "unblock", "delete", "reset"}:
            return None
        item = (Resource.ACCOUNTS, operation)
    elif match.view_name == "documents:transition":
        item = (Resource.DOCUMENTS, match.kwargs.get("operation"))
    if item is None:
        return None
    return metadata(*item, match.kwargs.get("pk"))


def record_denial(request, *, fallback=False, target=None):
    if getattr(request, "audit_denial_recorded", False):
        return
    fields = view_metadata(request)
    if fields is None and not fallback:
        return
    fields = fields or metadata(Resource.SESSION, Operation.ACCESS)
    actor = getattr(request, "access_user", None)
    if actor is None and request.user.is_authenticated:
        actor = request.user
    from apps.security.sessions import CONTEXT_KEY

    from .integration import session_scope

    context = getattr(request, "access_context", request.session.get(CONTEXT_KEY))
    record_event(
        request_context(
            request, actor=actor, target=target, scope=session_scope(context)
        ),
        Action.ACCESS_DENIED,
        Result.FAILURE,
        Reason.FORBIDDEN,
        metadata=fields,
    )
    request.audit_denial_recorded = True


@contextmanager
def audit_denials(context, resource, operation, resource_id=None):
    try:
        yield
    except PermissionDenied as error:
        record_event(
            context,
            Action.ACCESS_DENIED,
            Result.FAILURE,
            Reason.FORBIDDEN,
            metadata=metadata(resource, operation, resource_id),
        )
        error.audit_recorded = True
        raise


def record_hidden_denial(request, error):
    """Preserve a deliberate 404, ignoring genuinely missing/unmatched resources."""
    if getattr(getattr(error, "__context__", None), "audit_recorded", False):
        return
    fields = view_metadata(request)
    if fields is None or "resource_id" not in fields:
        return
    actor = getattr(request, "access_user", None)
    if fields["resource"] == Resource.ACCOUNTS:
        from apps.accounts.models import User

        target = User.objects.filter(
            pk=fields["resource_id"], deleted_at__isnull=False
        ).first()
        if target is not None:
            record_denial(request, target=target)
    elif fields["resource"] == Resource.DOCUMENTS:
        from apps.documents.models import Document
        from apps.documents.policies import can

        document = Document.objects.filter(pk=fields["resource_id"]).first()
        operation = (
            "read" if fields["operation"] == Operation.VIEW else fields["operation"]
        )
        if document is not None and (
            actor is None or not can(actor, operation, document)
        ):
            record_denial(request)
