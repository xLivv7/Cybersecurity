"""Reload both actor and document inside short transactions before mutation."""

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from apps.accounts.backends import password_expired
from apps.accounts.models import User
from apps.audit.access import audit_denials
from apps.audit.catalog import Resource
from apps.audit.checkpoints import require_writable
from apps.audit.integration import domain_context
from apps.security.selectors import get_security_settings
from apps.security.services import database_operation

from .models import Document
from .policies import can


def current_actor(actor):
    user = User.objects.filter(pk=actor.pk).first()
    if (
        user is None
        or not user.is_active
        or user.deleted_at is not None
        or user.session_version != actor.session_version
        or user.credential_mode != User.CredentialMode.PERMANENT
        or password_expired(user, get_security_settings(), timezone.now())
    ):
        raise PermissionDenied
    return user


@database_operation
def _create_document(actor, *, title, body):
    with transaction.atomic():
        require_writable()
        actor = current_actor(actor)
        if not can(actor, "create"):
            raise PermissionDenied
        return Document.objects.create(author=actor, title=title, body=body)


@database_operation
def _edit_document(actor, document_id, *, title, body):
    with transaction.atomic():
        require_writable()
        actor = current_actor(actor)
        document = Document.objects.get(pk=document_id)
        if not can(actor, "edit", document):
            raise PermissionDenied
        document.title, document.body = title, body
        document.save()
        return document


@database_operation
def _transition_document(actor, document_id, operation):
    with transaction.atomic():
        require_writable()
        actor = current_actor(actor)
        document = Document.objects.get(pk=document_id)
        if operation not in ("publish", "withdraw") or not can(
            actor, operation, document
        ):
            raise PermissionDenied
        document.status = (
            Document.Status.PUBLISHED
            if operation == "publish"
            else Document.Status.DRAFT
        )
        document.save()
        return document


def create_document(actor, *, title, body, audit_context=None):
    context = domain_context(actor, context=audit_context)
    with audit_denials(context, Resource.DOCUMENTS, "create"):
        return _create_document(actor, title=title, body=body)


def edit_document(actor, document_id, *, title, body, audit_context=None):
    context = domain_context(actor, context=audit_context)
    with audit_denials(context, Resource.DOCUMENTS, "edit", document_id):
        return _edit_document(actor, document_id, title=title, body=body)


def transition_document(actor, document_id, operation, *, audit_context=None):
    context = domain_context(actor, context=audit_context)
    with audit_denials(context, Resource.DOCUMENTS, operation, document_id):
        return _transition_document(actor, document_id, operation)
