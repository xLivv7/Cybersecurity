"""The list has one audited read and stable, bounded filtered snapshots."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.db import OperationalError

from apps.audit.catalog import Action, Reason, Result
from apps.audit.models import AuditEvent
from apps.audit.recorder import record_event, request_context

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("captcha_success")]
PASSWORD = "previous long passphrase"
URL = "/management/audit/"


@pytest.fixture
def admin_session(admin_factory, client, clock):
    user = admin_factory(password=PASSWORD, credential_mode="PERMANENT")
    assert (
        client.post("/login/", {"login": "ADMIN", "password": PASSWORD}).status_code
        == 302
    )
    return user


def add_event(
    actor,
    target=None,
    *,
    action=Action.ACCOUNT_EDITED,
    result=Result.SUCCESS,
    reason=Reason.ACCEPTED,
):
    from django.test import RequestFactory

    return record_event(
        request_context(
            RequestFactory().get("/"), actor=actor, target=target, scope="full"
        ),
        action,
        result,
        reason,
    )


def reads():
    return AuditEvent.objects.filter(action=Action.JOURNAL_VIEWED)


def ids(response):
    return [row["event"].pk for row in response.context["rows"]]


def test_first_read_excludes_itself_and_refresh_shows_previous_read(
    admin_session, client
):
    before = list(AuditEvent.objects.values_list("pk", flat=True))
    response = client.get(URL)
    assert response.status_code == 200
    assert set(ids(response)) == set(before)
    read = reads().get()
    assert read.pk not in ids(response)
    assert read.actor_id == admin_session.pk and read.scope == "full"
    assert read.metadata["count"] == len(before)
    assert read.metadata["snapshot_id"] == max(before)
    assert "no-store" in response.headers["Cache-Control"]
    assert read.pk in ids(client.get(URL))
    assert reads().count() == 2


def test_pagination_keeps_the_same_snapshot_when_new_events_arrive(
    admin_session, client
):
    for _ in range(52):
        add_event(admin_session)
    first = client.get(URL, {"action": Action.ACCOUNT_EDITED})
    assert len(ids(first)) == 50
    newest = add_event(admin_session)
    second = client.get(URL + first.context["links"]["next"])
    assert second.status_code == 200 and len(ids(second)) == 2
    assert not set(ids(first)) & set(ids(second))
    assert newest.pk not in ids(first) + ids(second)
    assert second.context["selection"].upper_id == first.context["selection"].upper_id
    assert (
        first.context["page_obj"].paginator.count
        == second.context["page_obj"].paginator.count
        == 52
    )
    assert reads().count() == 2


def test_filters_distinguish_actor_from_target(admin_session, user_factory, client):
    other = user_factory("other")
    own = add_event(admin_session, other)
    reverse = add_event(other, admin_session)
    params = {
        "actor": admin_session.pk,
        "target": other.pk,
        "action": Action.ACCOUNT_EDITED,
        "result": Result.SUCCESS,
    }
    response = client.get(URL, params)
    assert ids(response) == [own.pk] and reverse.pk not in ids(response)
    assert reads().get().metadata["actor_filter"] == admin_session.pk
    assert reads().get().metadata["target_filter"] == other.pk


def test_day_range_is_utc_and_includes_both_selected_calendar_days(
    admin_session, client, clock
):
    # Keep the authenticated context valid as the controlled clock advances.
    from apps.security.selectors import get_security_settings

    policy = get_security_settings()
    policy.idle_timeout_minutes = 5000
    policy.save()
    moments = [
        datetime(2026, 1, 1, 23, 59, 59, 999999, tzinfo=UTC),
        datetime(2026, 1, 2, tzinfo=UTC),
        datetime(2026, 1, 2, 23, 59, 59, 999999, tzinfo=UTC),
        datetime(2026, 1, 3, tzinfo=UTC),
    ]
    entries = []
    for moment in moments:
        clock.set(moment)
        entries.append(add_event(admin_session))
    response = client.get(
        URL,
        {
            "action": Action.ACCOUNT_EDITED,
            "from_date": "2026-01-02",
            "through_date": "2026-01-02",
        },
    )
    assert ids(response) == [entries[2].pk, entries[1].pk]
    assert "2026-01-02 00:00:00" in response.text
    assert "2026-01-03 00:00:00" not in response.text


@pytest.mark.parametrize(
    "params",
    [
        {"action": "unknown"},
        {"result": "maybe"},
        {"actor": "999999"},
        {"target": "1 OR 1=1"},
        {"from_date": "invalid"},
        {"from_date": "2026-02-02", "through_date": "2026-01-01"},
        {"through_date": "9999-12-31"},
        {"page": "-1"},
        {"page": "999999"},
        {"snapshot": "FORGED_TOKEN"},
        {"snapshot": "x" * 2049},
    ],
)
def test_invalid_filters_leave_one_failure_without_data_or_input_in_audit(
    admin_session, client, params
):
    response = client.get(URL, params)
    assert response.status_code == 400 and not ids(response)
    event = reads().get()
    assert event.result == Result.FAILURE and event.reason == Reason.FORM_INVALID
    assert event.metadata == {}


def test_duplicate_known_parameters_are_rejected(admin_session, client):
    response = client.get(URL + "?action=login&action=account_edited")
    assert response.status_code == 400 and reads().count() == 1


def test_signed_snapshot_cannot_be_reused_with_changed_filters(admin_session, client):
    page = client.get(URL)
    params = {"snapshot": page.context["selection"].token, "action": Action.LOGIN}
    assert client.get(URL, params).status_code == 400
    assert reads().filter(result=Result.FAILURE).count() == 1


def test_signed_snapshot_is_bound_to_password_session_version(admin_session, client):
    first = client.get(URL)
    token = first.context["selection"].token
    admin_session.session_version += 1
    admin_session.save()
    assert (
        client.post("/login/", {"login": "ADMIN", "password": PASSWORD}).status_code
        == 302
    )
    assert client.get(URL, {"snapshot": token}).status_code == 400


def test_empty_result_still_records_a_successful_read(admin_session, client):
    response = client.get(URL, {"action": Action.ALERT})
    assert response.status_code == 200 and ids(response) == []
    assert "Brak zdarzeń" in response.text
    assert reads().get().metadata["count"] == 0


def test_historical_identity_remains_filterable_after_account_deletion(
    admin_session, user_factory, client
):
    target = user_factory("historic-user")
    event = add_event(admin_session, target)
    target_id = target.pk
    target.delete()
    response = client.get(URL, {"target": target_id})
    assert event.pk in ids(response)
    assert "historic-user" in response.text


@pytest.mark.parametrize("role", ["MANAGER", "EDITOR", "EMPLOYEE", "READER"])
def test_other_roles_have_no_list_or_navigation(role, user_factory, clock, client):
    user = user_factory(
        "reader", role=role, password=PASSWORD, credential_mode="PERMANENT"
    )
    client.post("/login/", {"login": user.username, "password": PASSWORD})
    assert URL not in client.get("/").text
    response = client.get(URL)
    assert response.status_code == 403
    assert not reads().exists()
    assert (
        AuditEvent.objects.get(action=Action.ACCESS_DENIED).metadata["resource"]
        == "audit"
    )


def test_anonymous_and_limited_context_cannot_read_journal(
    admin_factory, client, clock
):
    assert client.get(URL).url == "/login/"
    admin_factory(password=PASSWORD)
    client.post("/login/", {"login": "ADMIN", "password": PASSWORD})
    response = client.get(URL)
    assert response.url == "/password/required/"
    assert URL not in response.text and not reads().exists()


def test_failed_read_audit_never_returns_the_selected_records(admin_session, client):
    with patch(
        "apps.audit.recorder.ensure_schema",
        side_effect=OperationalError("PRIVATE_ERROR"),
    ):
        response = client.get(URL)
    assert response.status_code == 503
    assert (
        "PRIVATE_ERROR" not in response.text and "journal_started" not in response.text
    )
    assert not reads().exists()
