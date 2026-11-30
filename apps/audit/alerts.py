"""Bounded ADMIN notifications, validated against their immutable audit records."""

from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.urls import reverse

from .catalog import Action, Reason, Result
from .checkpoints import require_writable
from .models import SecurityAlert
from .recorder import AuditUnavailable, record_event
from .selectors import select_audit


def load_alerts(actor, context, *, snapshot="", page=1, per_page=20):
    with transaction.atomic():
        selection = select_audit(
            {
                "actor": None,
                "target": None,
                "from_date": None,
                "through_date": None,
                "action": Action.ALERT,
                "result": "",
                "event_id": None,
                "snapshot": snapshot,
            },
            actor,
        )
        require_writable()
        records = SecurityAlert.objects.filter(
            audit_event_id__in=selection.queryset().values("pk")
        ).select_related("source_event", "audit_event")
        paginator = Paginator(records, per_page)
        if paginator.count != selection.queryset().count():
            raise AuditUnavailable()
        current = paginator.page(page)
        rows = []
        for alert in current.object_list:
            try:
                alert.clean()
            except ValidationError:
                raise AuditUnavailable() from None
            rows.append(
                {
                    "alert": alert,
                    "source_url": reverse("audit:list")
                    + "?"
                    + urlencode({"event_id": alert.source_event_id}),
                    "audit_url": reverse("audit:list")
                    + "?"
                    + urlencode({"event_id": alert.audit_event_id}),
                }
            )
        links = {}
        for name, number in [
            (
                "previous",
                current.previous_page_number() if current.has_previous() else None,
            ),
            ("next", current.next_page_number() if current.has_next() else None),
        ]:
            if number:
                links[name] = "?" + urlencode(
                    {"snapshot": selection.token, "page": number}
                )
        record_event(
            context,
            Action.JOURNAL_VIEWED,
            Result.SUCCESS,
            Reason.ACCEPTED,
            metadata=selection.audit_metadata(paginator.count),
        )
        return {
            "rows": rows,
            "page_obj": current,
            "links": links,
            "selection": selection,
        }
