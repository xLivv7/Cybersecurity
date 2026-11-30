"""Cross-flow privacy, stale access and UTC boundaries for the audit UI."""

import csv
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.db import OperationalError, connection
from django.test import Client, RequestFactory

from apps.audit.catalog import Action, Reason, Result
from apps.audit.forms import AuditFilterForm
from apps.audit.models import AuditEvent
from apps.audit.recorder import record_event, request_context
from apps.security.selectors import get_security_settings
from apps.security.services import issue_temporary_credential

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
URL = "/management/audit/"
EXPORT = URL + "export/"
PASSWORD = "previous long passphrase"


@pytest.fixture
def actor(admin_factory, client, clock):
    user = admin_factory(
        password=PASSWORD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    return user


def csv_rows(response):
    return list(
        csv.DictReader(StringIO(response.content.decode("utf-8-sig")), delimiter=";")
    )


def test_all_filters_have_identical_actor_target_and_utc_semantics(
    actor, user_factory, clock, client
):
    target = user_factory("target")
    context = request_context(RequestFactory().get("/"), actor=actor, target=target)
    wanted = []
    for moment in [
        datetime(2026, 1, 1, 23, 59, 59, 999999, tzinfo=UTC),
        datetime(2026, 1, 2, tzinfo=UTC),
        datetime(2026, 1, 2, 23, 59, 59, 999999, tzinfo=UTC),
        datetime(2026, 1, 3, tzinfo=UTC),
    ]:
        clock.set(moment)
        wanted.append(
            record_event(context, Action.ROLE_CHANGED, Result.SUCCESS, Reason.ACCEPTED)
        )
    policy = get_security_settings()
    policy.idle_timeout_minutes = 5000
    policy.save()
    page = client.get(
        URL,
        {
            "actor": actor.pk,
            "target": target.pk,
            "from_date": "2026-01-02",
            "through_date": "2026-01-02",
            "action": Action.ROLE_CHANGED,
            "result": Result.SUCCESS,
        },
    )
    response = client.post(EXPORT, page.context["export_parameters"])
    expected = [wanted[2].pk, wanted[1].pk]
    assert [row["event"].pk for row in page.context["rows"]] == expected
    assert [int(row["ID"]) for row in csv_rows(response)] == expected


@pytest.mark.parametrize("mode", ["INITIAL", "RESET", "EXPIRED"])
def test_every_limited_admin_context_is_denied_list_and_export(
    mode, admin_factory, clock, client
):
    user = admin_factory(
        password=PASSWORD,
        credential_mode="INITIAL" if mode == "INITIAL" else "PERMANENT",
        password_changed_at=clock.now(),
    )
    secret = PASSWORD
    if mode == "RESET":
        secret = issue_temporary_credential(user.pk).secret
    elif mode == "EXPIRED":
        policy = get_security_settings()
        policy.password_max_age_days = 1
        policy.save()
        clock.advance(timedelta(days=1))
    client.post("/login/", {"login": "ADMIN", "password": secret})
    assert client.get(URL).url == "/password/required/"
    response = client.post(EXPORT, {"snapshot": "pretend"})
    assert (
        response.url == "/password/required/" and "Content-Disposition" not in response
    )
    assert not AuditEvent.objects.filter(
        action__in=[Action.JOURNAL_VIEWED, Action.JOURNAL_EXPORTED]
    ).exists()
    assert AuditEvent.objects.filter(action=Action.ACCESS_DENIED).count() == 2


def test_expired_signed_range_requires_a_new_snapshot(actor, client):
    with patch("django.core.signing.time.time", return_value=1_800_000_000):
        page = client.get(URL)
    with patch("django.core.signing.time.time", return_value=1_800_003_601):
        assert (
            client.get(URL, {"snapshot": page.context["selection"].token}).status_code
            == 400
        )
        response = client.post(EXPORT, page.context["export_parameters"])
    assert response.status_code == 400 and "Content-Disposition" not in response


@pytest.mark.parametrize("export", [False, True])
def test_actor_version_is_rechecked_after_form_construction(actor, client, export):
    data = client.get(URL).context["export_parameters"] if export else {}
    original = AuditFilterForm.__init__

    def reset_after_form(form, *args, **kwargs):
        original(form, *args, **kwargs)
        type(actor).objects.filter(pk=actor.pk).update(
            session_version=actor.session_version + 1
        )

    with patch.object(AuditFilterForm, "__init__", reset_after_form):
        response = client.post(EXPORT, data) if export else client.get(URL)
    assert response.status_code == 403 and "Content-Disposition" not in response
    assert not AuditEvent.objects.filter(
        action=Action.JOURNAL_EXPORTED, result=Result.SUCCESS
    ).exists()


def test_html_is_escaped_and_out_of_schema_metadata_is_not_disclosed(actor, client):
    context = replace(
        request_context(RequestFactory().get("/"), actor=actor),
        actor_label='<img src=x onerror="alert(1)">',
    )
    event = record_event(
        context, Action.ACCOUNT_EDITED, Result.SUCCESS, Reason.ACCEPTED
    )
    # Simulate an invalid imported/externally inserted row in the isolated DB.
    # Existing rows and SQL guards remain untouched.
    fields = [
        field for field in AuditEvent._meta.concrete_fields if not field.primary_key
    ]
    columns = ", ".join(connection.ops.quote_name(field.column) for field in fields)
    values = ", ".join(
        "%s" if field.name == "metadata" else connection.ops.quote_name(field.column)
        for field in fields
    )
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO audit_auditevent ({columns}) SELECT {values} FROM audit_auditevent WHERE id = %s",
            ['{"password":"PRIVATE_METADATA_SECRET"}', event.pk],
        )
    page = client.get(URL, {"action": Action.ACCOUNT_EDITED})
    assert "&lt;img" in page.text and "<img src=x" not in page.text
    assert "PRIVATE_METADATA_SECRET" not in page.text
    response = client.post(EXPORT, page.context["export_parameters"])
    assert "PRIVATE_METADATA_SECRET" not in response.content.decode("utf-8-sig")
    assert any(
        row["Metadane"] == "Nieprawidłowe metadane" for row in csv_rows(response)
    )


def test_csrf_denial_is_private_and_cannot_be_cached(actor, client):
    page = client.get(URL)
    protected = Client(enforce_csrf_checks=True)
    protected.cookies = client.cookies
    response = protected.post(EXPORT, page.context["export_parameters"])
    assert response.status_code == 403 and "no-store" in response["Cache-Control"]
    assert not AuditEvent.objects.filter(action=Action.JOURNAL_EXPORTED).exists()


@pytest.mark.parametrize("export", [False, True])
def test_unavailable_audit_storage_does_not_expose_sql_or_data(actor, client, export):
    data = client.get(URL).context["export_parameters"] if export else {}
    with patch(
        "apps.audit.forms.identity_choices",
        side_effect=OperationalError("PRIVATE_SQL_FAILURE"),
    ):
        response = client.post(EXPORT, data) if export else client.get(URL)
    assert response.status_code == 503 and "PRIVATE_SQL_FAILURE" not in response.text
    assert "Content-Disposition" not in response
