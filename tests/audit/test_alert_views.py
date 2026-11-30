"""ADMIN notification pages, exact journal links and passive session behavior."""

import csv
from dataclasses import replace
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.db import OperationalError, connection
from django.test import RequestFactory

from apps.audit.catalog import Action, Reason, Result
from apps.audit.checkpoints import inspect_integrity
from apps.audit.models import AuditEvent, DetectionState, SecurityAlert
from apps.audit.recorder import record_event, request_context
from apps.security.services import issue_temporary_credential
from apps.security.sessions import CONTEXT_KEY

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
URL = "/management/audit/alerts/"
OLD = "known previous passphrase 123!"


@pytest.fixture
def admin_session(admin_factory, client, clock):
    user = admin_factory(
        password=OLD, credential_mode="PERMANENT", password_changed_at=clock.now()
    )
    client.post("/login/", {"login": "ADMIN", "password": OLD})
    return user


def make_alerts(target, clock, *, login=True, password=True, label=None):
    context = request_context(
        RequestFactory().post("/"), target=target, login=target.username
    )
    if label:
        context = replace(context, target_label=label)
    if login:
        for _ in range(5):
            record_event(
                context, Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS
            )
    if password:
        password_context = request_context(
            RequestFactory().post("/"), actor=target, target=target, scope="full"
        )
        for _ in range(3):
            record_event(
                password_context,
                Action.PASSWORD_CHANGE,
                Result.FAILURE,
                Reason.OLD_SECRET_INVALID,
            )


def test_both_notifications_preview_exact_journal_links_and_csv(
    admin_session, user_factory, client, clock
):
    target = user_factory("worker")
    make_alerts(target, clock)
    root = client.get("/")
    assert (
        "Seria błędnych logowań" in root.text
        and "Seria nieudanych zmian hasła" in root.text
    )
    response = client.get(URL)
    assert response.status_code == 200 and "no-store" in response["Cache-Control"]
    assert len(response.context["rows"]) == 2
    before = SecurityAlert.objects.count()
    for row in response.context["rows"]:
        for name, pk in [
            ("source_url", row["alert"].source_event_id),
            ("audit_url", row["alert"].audit_event_id),
        ]:
            page = client.get(row[name])
            assert [value["event"].pk for value in page.context["rows"]] == [pk]
            assert AuditEvent.objects.latest("id").metadata["event_filter"] == pk
            exported = client.post(
                "/management/audit/export/", page.context["export_parameters"]
            )
            rows = list(
                csv.DictReader(
                    StringIO(exported.content.decode("utf-8-sig")), delimiter=";"
                )
            )
            assert [int(value["ID"]) for value in rows] == [pk]
    assert SecurityAlert.objects.count() == before


def test_unknown_identity_and_labels_are_safe(
    admin_session, user_factory, client, clock
):
    context = request_context(
        RequestFactory().post("/login/"), login="PRIVATE_UNKNOWN_LOGIN"
    )
    for _ in range(5):
        record_event(context, Action.LOGIN, Result.FAILURE, Reason.INVALID_CREDENTIALS)
    target = user_factory("worker")
    make_alerts(target, clock, password=False, label="<img src=x onerror=alert(1)>")
    response = client.get(URL)
    assert "Nieznane konto" in response.text
    assert "PRIVATE_UNKNOWN_LOGIN" not in response.text
    assert "&lt;img" in response.text and "<img src=x" not in response.text


@pytest.mark.parametrize("role", ["MANAGER", "EDITOR", "EMPLOYEE", "READER"])
def test_other_roles_have_no_notifications_or_navigation(
    role, user_factory, client, clock
):
    user = user_factory(
        "viewer",
        role=role,
        password=OLD,
        credential_mode="PERMANENT",
        password_changed_at=clock.now(),
    )
    make_alerts(user, clock)
    client.post("/login/", {"login": "viewer", "password": OLD})
    assert "Alerty bezpieczeństwa" not in client.get("/").text
    response = client.get(URL)
    assert response.status_code == 403 and "Seria błędnych logowań" not in response.text
    assert AuditEvent.objects.filter(action=Action.ACCESS_DENIED).exists()


@pytest.mark.parametrize("mode", ["INITIAL", "RESET", "EXPIRED"])
def test_limited_admin_cannot_read_alerts(mode, admin_factory, client, clock):
    user = admin_factory(
        password=OLD,
        credential_mode="INITIAL" if mode == "INITIAL" else "PERMANENT",
        password_changed_at=clock.now(),
    )
    secret = OLD
    if mode == "RESET":
        secret = issue_temporary_credential(user.pk).secret
    if mode == "EXPIRED":
        from apps.security.selectors import get_security_settings

        policy = get_security_settings()
        policy.password_max_age_days = 1
        policy.save()
        clock.advance(timedelta(days=1))
    client.post("/login/", {"login": "ADMIN", "password": secret})
    assert client.get(URL).url == "/password/required/"


def test_pagination_preserves_snapshot_and_no_duplicate_on_reload(
    admin_session, user_factory, clock, client
):
    user = user_factory("worker")
    for _ in range(21):
        make_alerts(user, clock, password=False)
        clock.advance(timedelta(seconds=301))
    # The seed deliberately advances time; establish a current full session.
    client.cookies.clear()
    client.post("/login/", {"login": "ADMIN", "password": OLD})
    page = client.get(URL)
    first = [row["alert"].pk for row in page.context["rows"]]
    assert len(first) == 20 and page.context["page_obj"].paginator.count == 21
    make_alerts(user, clock, password=False)
    link = page.context["links"]["next"]
    second = client.get(URL + link)
    assert len(second.context["rows"]) == 1 and not {
        row["alert"].pk for row in second.context["rows"]
    } & set(first)
    assert second.context["selection"].upper_id == page.context["selection"].upper_id
    assert client.get(URL).context["page_obj"].paginator.count == 22
    assert SecurityAlert.objects.count() == 22


@pytest.mark.parametrize("query", ["?page=0", "?snapshot=bad", "?page=1&page=2"])
def test_invalid_scope_is_controlled_and_audited(admin_session, client, query):
    response = client.get(URL + query)
    assert response.status_code == 400
    assert AuditEvent.objects.latest("id").result == Result.FAILURE
    assert "no-store" in response["Cache-Control"]


def test_session_status_polling_neither_reads_alerts_nor_renews_session(
    admin_session, user_factory, clock, client
):
    make_alerts(user_factory("worker"), clock)
    client.get(URL)
    context = client.session[CONTEXT_KEY].copy()
    events = AuditEvent.objects.count()
    clock.advance(timedelta(seconds=30))
    for _ in range(3):
        assert client.get("/session/status/").status_code == 200
    assert (
        client.session[CONTEXT_KEY] == context and AuditEvent.objects.count() == events
    )


def test_dashboard_survives_unavailable_alerts_and_keeps_verification(
    admin_session, client
):
    with patch(
        "apps.audit.alerts.load_alerts",
        side_effect=OperationalError("PRIVATE_SQL"),
    ):
        response = client.get("/")
    assert (
        response.status_code == 200
        and "Sprawdź integralność dziennika" in response.text
    )
    assert (
        "Alerty są chwilowo niedostępne" in response.text
        and "PRIVATE_SQL" not in response.text
    )


def test_alert_page_and_own_read_survive_restart(
    file_database, admin_session, user_factory, clock, client
):
    make_alerts(user_factory("worker"), clock)
    assert client.get(URL).context["page_obj"].paginator.count == 2
    connection.close()
    assert client.get(URL).context["page_obj"].paginator.count == 2
    assert inspect_integrity().status == "intact"


def test_retention_leaves_alerts_state_history_and_digests(
    file_database, user_factory, clock
):
    make_alerts(user_factory("worker"), clock)
    before = (
        list(SecurityAlert.objects.values()),
        list(DetectionState.objects.values()),
        list(AuditEvent.objects.values()),
    )
    clock.advance(timedelta(days=8))
    call_command("purge_security_events", execute=True, stdout=StringIO())
    assert before == (
        list(SecurityAlert.objects.values()),
        list(DetectionState.objects.values()),
        list(AuditEvent.objects.values()),
    )
    assert inspect_integrity().status == "intact"


def test_anonymous_cannot_read_notifications(client):
    response = client.get(URL)
    assert response.status_code == 302 and "/login/" in response.url


@pytest.mark.parametrize("damage", ["count", "missing_link"])
def test_inconsistent_notification_links_are_not_presented(
    admin_session, user_factory, clock, client, damage
):
    from importlib import import_module

    make_alerts(user_factory("worker"), clock, password=False)
    protection = import_module("apps.audit.migrations.0006_alert_protection")
    with connection.cursor() as cursor:
        if damage == "count":
            cursor.execute("DROP TRIGGER alert_no_update")
            cursor.execute("UPDATE audit_securityalert SET count=99")
            cursor.execute(protection.UPDATE_TRIGGER)
        else:
            cursor.execute("DROP TRIGGER alert_no_delete")
            cursor.execute("DELETE FROM audit_securityalert")
            cursor.execute(protection.DELETE_TRIGGER)
    assert client.get(URL).status_code == 503
    root = client.get("/")
    assert root.status_code == 200 and "Alerty są chwilowo niedostępne" in root.text
