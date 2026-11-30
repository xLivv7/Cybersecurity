"""Export keeps the list's scope, audits before delivery and neutralizes CSV cells."""

import csv
from datetime import UTC, datetime
from io import StringIO
from unittest.mock import patch

import pytest
from django.db import OperationalError, connection
from django.test import Client

from apps.audit.catalog import Action, Reason, Result
from apps.audit.export import csv_content
from apps.audit.models import AuditEvent
from apps.audit.recorder import operator_context, record_event

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
URL = "/management/audit/"
EXPORT = URL + "export/"
PASSWORD = "previous long passphrase"


@pytest.fixture
def admin_session(admin_factory, client, clock):
    user = admin_factory(password=PASSWORD, credential_mode="PERMANENT")
    assert (
        client.post("/login/", {"login": "ADMIN", "password": PASSWORD}).status_code
        == 302
    )
    return user


def parse(content):
    return list(csv.DictReader(StringIO(content.decode("utf-8-sig")), delimiter=";"))


def exports():
    return AuditEvent.objects.filter(action=Action.JOURNAL_EXPORTED)


def test_export_uses_the_same_scope_as_list_and_excludes_its_own_actions(
    admin_session, client
):
    page = client.get(URL)
    original_ids = {row["event"].pk for row in page.context["rows"]}
    later = record_event(
        operator_context(), Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS
    )
    response = client.post(EXPORT, page.context["export_parameters"])
    assert response.status_code == 200
    rows = parse(response.content)
    assert {int(row["ID"]) for row in rows} == original_ids
    assert later.pk not in {int(row["ID"]) for row in rows}
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert response["Content-Disposition"].startswith('attachment; filename="audit-')
    assert response["X-Audit-Snapshot-ID"] == str(page.context["selection"].upper_id)
    assert "no-store" in response["Cache-Control"]
    event = exports().get()
    assert event.result == Result.SUCCESS and event.metadata["count"] == len(rows)
    assert event.pk not in {int(row["ID"]) for row in rows}
    assert all(row["Czas UTC"].endswith("Z") for row in rows)


def test_export_covers_all_filtered_pages_not_only_the_current_page(
    admin_session, client
):
    for _ in range(52):
        record_event(
            operator_context(), Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS
        )
    page = client.get(URL, {"action": Action.LOGIN, "result": Result.FAILURE})
    assert len(page.context["rows"]) == 50
    response = client.post(EXPORT, page.context["export_parameters"])
    rows = parse(response.content)
    assert len(rows) == 52
    assert all(
        row["Akcja"] == Action.LOGIN and row["Wynik"] == Result.FAILURE for row in rows
    )


def test_export_is_post_only_and_requires_csrf(admin_session, client):
    page = client.get(URL)
    assert client.get(EXPORT).status_code == 405
    protected = Client(enforce_csrf_checks=True)
    protected.cookies = client.cookies
    data = page.context["export_parameters"]
    assert protected.post(EXPORT, data).status_code == 403
    assert not exports().exists()
    data = {**data, "csrfmiddlewaretoken": protected.cookies["csrftoken"].value}
    assert protected.post(EXPORT, data).status_code == 200
    assert exports().count() == 1


@pytest.mark.parametrize(
    "params", [{}, {"snapshot": "FORGED"}, {"snapshot": "x" * 2049}]
)
def test_invalid_scope_never_downloads_a_partial_file(admin_session, client, params):
    response = client.post(EXPORT, params)
    assert response.status_code == 400 and "Content-Disposition" not in response
    assert exports().get().result == Result.FAILURE


def test_audit_failure_prevents_csv_delivery(admin_session, client):
    data = client.get(URL).context["export_parameters"]
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_ERROR"),
    ):
        response = client.post(EXPORT, data)
    assert response.status_code == 503 and "Content-Disposition" not in response
    assert "PRIVATE_ERROR" not in response.text and not exports().exists()


@pytest.mark.parametrize("count, expected", [(10_000, 200), (10_001, 400)])
def test_real_export_limit_has_no_silent_truncation(
    admin_session, client, clock, count, expected
):
    # Seed valid synthetic append-only rows efficiently. No trigger is disabled.
    with connection.cursor() as cursor:
        cursor.execute(
            """
            WITH RECURSIVE entries(n) AS (
                SELECT 1 UNION ALL SELECT n + 1 FROM entries WHERE n < %s
            )
            INSERT INTO audit_auditevent
              (occurred_at, action, result, reason, actor_kind, actor_id, actor_label,
               target_id, target_label, identity_key, ip_address, ip_status, scope, metadata)
            SELECT %s, 'login', 'failure', 'invalid_credentials', 'anonymous', NULL, '',
                   NULL, '', '', '192.0.2.1', 'known', '', '{}' FROM entries
        """,
            [count, clock.now().replace(tzinfo=None).isoformat(sep=" ")],
        )
    page = client.get(URL, {"action": Action.LOGIN, "result": Result.FAILURE})
    response = client.post(EXPORT, page.context["export_parameters"])
    assert response.status_code == expected
    event = exports().get()
    assert event.metadata["count"] == count
    if expected == 200:
        assert len(parse(response.content)) == count and event.result == Result.SUCCESS
    else:
        assert "Content-Disposition" not in response
        assert "10 000" in response.text and event.result == Result.FAILURE


@pytest.mark.parametrize(
    "value",
    [
        "=1+1",
        "+SUM(A1)",
        "-42",
        "@SUM(A1)",
        " \t=1+1",
        "\r\n=cmd",
        "＝1+1",
        "＋1",
        "－1",
        "＠sum",
        "'=1+1",
        '"+cmd',
        "\ufeff=1+1",
    ],
)
def test_formula_prefixes_are_literal_text_in_parsed_csv(value):
    event = AuditEvent(
        pk=42,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        action=Action.ACCOUNT_EDITED,
        result=Result.SUCCESS,
        reason=Reason.ACCEPTED,
        actor_kind="user",
        actor_id=1,
        actor_label=value,
        ip_status="local",
    )
    row = parse(csv_content([event]))[0]
    assert row["Wykonawca"].startswith("Tekst: ")
    assert all(char not in row["Wykonawca"] for char in "\r\n\t")
    assert len(row) == 16


def test_csv_quoting_unicode_and_invalid_metadata_do_not_leak_or_split_fields():
    value = 'Łukasz; "Jan", test'
    event = AuditEvent(
        pk=42,
        occurred_at=datetime(2026, 1, 1, tzinfo=UTC),
        action=Action.ACCOUNT_EDITED,
        result=Result.SUCCESS,
        reason=Reason.ACCEPTED,
        actor_kind="user",
        actor_id=1,
        actor_label=value,
        ip_status="local",
        metadata={"password": "PRIVATE_SECRET"},
    )
    content = csv_content([event])
    row = parse(content)[0]
    assert row["Wykonawca"] == value and len(row) == 16
    assert row["Metadane"] == "Nieprawidłowe metadane"
    assert "PRIVATE_SECRET" not in content.decode("utf-8-sig")


@pytest.mark.parametrize("role", ["MANAGER", "EDITOR", "EMPLOYEE", "READER"])
def test_other_roles_cannot_export_using_an_admin_snapshot(
    admin_session, client, user_factory, role
):
    data = client.get(URL).context["export_parameters"]
    user = user_factory(
        "other", password=PASSWORD, role=role, credential_mode="PERMANENT"
    )
    client.post("/logout/")
    client.post("/login/", {"login": user.username, "password": PASSWORD})
    response = client.post(EXPORT, data)
    assert response.status_code == 403 and "Content-Disposition" not in response
    assert not exports().exists()
    assert (
        AuditEvent.objects.filter(
            action=Action.ACCESS_DENIED,
            metadata__resource="audit",
            metadata__operation="export",
        ).count()
        == 1
    )
