"""Denials retain the existing HTTP contract and produce exactly one event."""

import json
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.http import Http404

from apps.audit.catalog import Action, Result
from apps.audit.models import AuditEvent
from apps.documents.models import Document
from apps.documents.services import create_document, edit_document, transition_document

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
PASSWORD = "previous long passphrase"


def sign_in(client, user):
    assert (
        client.post(
            "/login/", {"login": user.username, "password": PASSWORD}
        ).status_code
        == 302
    )


def denials():
    return AuditEvent.objects.filter(action=Action.ACCESS_DENIED).order_by("pk")


@pytest.mark.parametrize("role", ["MANAGER", "EDITOR", "EMPLOYEE", "READER"])
@pytest.mark.parametrize(
    "path, resource",
    [
        ("/management/users/", "accounts"),
        ("/management/users/new/", "accounts"),
        ("/management/security/", "settings"),
    ],
)
def test_other_roles_leave_one_denial_without_reading_form_data(
    role, path, resource, user_factory, client, clock
):
    actor = user_factory(
        "actor", role=role, password=PASSWORD, credential_mode="PERMANENT"
    )
    sign_in(client, actor)
    response = client.post(
        path + "?token=QUERY_SECRET",
        {"password": "FORM_SECRET", "first_name": "PRIVATE_NAME"},
        REMOTE_ADDR="192.0.2.42",
    )
    assert response.status_code == 403
    event = denials().get()
    assert event.actor_id == actor.pk and event.result == Result.FAILURE
    assert event.ip_address == "192.0.2.42" and event.scope == "full"
    assert event.metadata["resource"] == resource
    text = json.dumps(list(AuditEvent.objects.values()), default=str)
    for secret in ["QUERY_SECRET", "FORM_SECRET", "PRIVATE_NAME"]:
        assert secret not in text


@pytest.mark.parametrize(
    "operation, method",
    [
        ("view", "get"),
        ("edit", "get"),
        ("publish", "post"),
        ("withdraw", "post"),
        ("create", "post"),
    ],
)
def test_document_denial_never_copies_content_or_duplicates_service_errors(
    operation, method, user_factory, client, clock
):
    actor = user_factory(
        "reader", role="READER", password=PASSWORD, credential_mode="PERMANENT"
    )
    author = user_factory("author")
    document = Document.objects.create(
        title="PRIVATE_TITLE", body="PRIVATE_BODY", author=author
    )
    sign_in(client, actor)
    path = {
        "view": f"/documents/{document.pk}/",
        "edit": f"/documents/{document.pk}/edit/",
        "publish": f"/documents/{document.pk}/publish/",
        "withdraw": f"/documents/{document.pk}/withdraw/",
        "create": "/documents/new/",
    }[operation]
    response = getattr(client, method)(
        path, {"title": "SUBMITTED_TITLE_SECRET", "body": "SUBMITTED_BODY_SECRET"}
    )
    assert response.status_code == 403
    assert denials().count() == 1
    event = denials().get()
    assert event.metadata["resource"] == "documents"
    assert event.metadata["operation"] == operation
    assert event.actor_id == actor.pk
    serialized = json.dumps(event.metadata)
    assert "PRIVATE_" not in serialized and "SECRET" not in serialized
    assert document.title not in response.text and document.body not in response.text


@pytest.mark.parametrize("operation", ["create", "edit", "publish"])
def test_direct_document_service_denial_is_still_audited(operation, user_factory):
    actor = user_factory("reader", credential_mode="PERMANENT", role="READER")
    author = user_factory("author")
    document = Document.objects.create(title="Private", body="Private", author=author)
    with pytest.raises(PermissionDenied) as error:
        if operation == "create":
            create_document(actor, title="new", body="new")
        elif operation == "edit":
            edit_document(actor, document.pk, title="new", body="new")
        else:
            transition_document(actor, document.pk, "publish")
    assert error.value.audit_recorded is True
    assert denials().count() == 1
    assert denials().get().ip_status == "local"
    document.refresh_from_db()
    assert document.title == "Private" and document.status == "DRAFT"


def test_deleted_account_404_is_audited_without_changing_the_response(
    admin_factory, user_factory, clock, client
):
    actor = admin_factory(password=PASSWORD, credential_mode="PERMANENT")
    target = user_factory("deleted")
    target.is_active = False
    target.deleted_at = clock.now()
    target.save()
    sign_in(client, actor)
    response = client.get(f"/management/users/{target.pk}/edit/")
    assert response.status_code == 404
    event = denials().get()
    assert event.actor_id == actor.pk and event.target_id == target.pk
    assert target.username not in response.text


def test_hidden_document_404_and_normal_404_are_distinguished(
    user_factory, clock, client
):
    actor = user_factory(
        "reader", role="READER", password=PASSWORD, credential_mode="PERMANENT"
    )
    document = Document.objects.create(
        title="PRIVATE_TITLE", body="PRIVATE_BODY", author=user_factory("other")
    )
    sign_in(client, actor)
    # Exercise the existing hidden-404 boundary without changing its status or
    # introducing a different permission contract into the application views.
    with patch("apps.documents.views.get_object_or_404", side_effect=Http404):
        assert client.get(f"/documents/{document.pk}/").status_code == 404
    assert denials().count() == 1
    for path in ["/unmatched/url/", "/documents/999999/", "/management/unknown/"]:
        assert client.get(path).status_code == 404
    assert denials().count() == 1


def test_anonymous_protected_request_is_logged_but_unknown_url_is_not(client):
    assert client.get("/documents/?password=QUERY_SECRET").status_code == 302
    event = denials().get()
    assert event.actor_kind == "anonymous" and event.metadata["resource"] == "documents"
    assert "QUERY_SECRET" not in json.dumps(event.metadata)
    assert client.get("/totally-unknown/").status_code == 404
    assert denials().count() == 1


def test_limited_context_denial_is_one_event_and_not_a_password_failure(
    admin_factory, client, clock
):
    actor = admin_factory(password=PASSWORD)
    sign_in(client, actor)
    assert client.get("/management/users/").url == "/password/required/"
    event = denials().get()
    assert event.actor_id == actor.pk and event.scope == "INITIAL"
    assert not AuditEvent.objects.filter(action=Action.PASSWORD_CHANGE).exists()
    client.get("/login/")
    assert denials().count() == 1


def test_failed_denial_audit_is_closed_and_private(user_factory, client, clock):
    actor = user_factory("reader", password=PASSWORD, credential_mode="PERMANENT")
    sign_in(client, actor)
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_DB_SECRET"),
    ):
        response = client.get("/management/users/")
    assert response.status_code == 503 and "PRIVATE_DB_SECRET" not in response.text
    assert "no-store" in response.headers["Cache-Control"]
    assert not denials().exists()


def test_untrusted_operation_is_reduced_to_a_fixed_code(user_factory, client, clock):
    actor = user_factory(
        "reader", role="READER", password=PASSWORD, credential_mode="PERMANENT"
    )
    document = Document.objects.create(
        title="private", body="private", author=user_factory("other")
    )
    sign_in(client, actor)
    assert (
        client.post(f"/documents/{document.pk}/UNTRUSTED_OPERATION/").status_code == 403
    )
    assert denials().get().metadata == {
        "resource": "documents",
        "operation": "access",
        "resource_id": document.pk,
    }
