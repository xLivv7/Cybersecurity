"""One filter contract and signed, actor-bound snapshot for paging and export."""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import Max

from .models import AuditEvent

PAGE_SIZE = 50
SNAPSHOT_SALT = "audit.snapshot.v2"
SNAPSHOT_MAX_AGE = 3600


@dataclass(frozen=True)
class AuditSelection:
    filters: dict
    upper_id: int
    token: str

    def queryset(self):
        records = AuditEvent.objects.filter(pk__lte=self.upper_id)
        if self.filters["event_id"] is not None:
            records = records.filter(pk=self.filters["event_id"])
        for field in ("actor", "target"):
            if self.filters[field] is not None:
                records = records.filter(**{f"{field}_id": self.filters[field]})
        for field in ("action", "result"):
            if self.filters[field]:
                records = records.filter(**{field: self.filters[field]})
        if self.filters["from_date"]:
            start = datetime.combine(
                datetime.fromisoformat(self.filters["from_date"]).date(), time.min, UTC
            )
            records = records.filter(occurred_at__gte=start)
        if self.filters["through_date"]:
            end = datetime.combine(
                datetime.fromisoformat(self.filters["through_date"]).date()
                + timedelta(days=1),
                time.min,
                UTC,
            )
            records = records.filter(occurred_at__lt=end)
        return records.order_by("-occurred_at", "-id")

    def audit_metadata(self, count):
        fields = {"snapshot_id": self.upper_id, "count": count}
        for name in ("from_date", "through_date"):
            if self.filters[name]:
                fields[name] = self.filters[name]
        for source, destination in [
            ("event_id", "event_filter"),
            ("actor", "actor_filter"),
            ("target", "target_filter"),
            ("action", "action_filter"),
            ("result", "result_filter"),
        ]:
            if self.filters[source] not in (None, ""):
                fields[destination] = self.filters[source]
        return fields

    def query_parameters(self):
        return {
            key: value for key, value in self.filters.items() if value not in (None, "")
        }


def select_audit(cleaned_data, actor):
    from apps.accounts.services import require_administrator

    # Recheck the actor in the caller's transaction, after form construction.
    require_administrator(actor)
    filters = {
        name: cleaned_data[name]
        for name in ("actor", "target", "from_date", "through_date", "action", "result")
    }
    filters["event_id"] = cleaned_data.get("event_id")
    for name in ("from_date", "through_date"):
        filters[name] = filters[name].isoformat() if filters[name] else ""
    token = cleaned_data.get("snapshot")
    if token:
        try:
            payload = signing.loads(token, salt=SNAPSHOT_SALT, max_age=SNAPSHOT_MAX_AGE)
            if (
                type(payload) is not dict
                or payload.keys() != {"upper_id", "filters", "user_id", "version"}
                or type(payload["upper_id"]) is not int
                or not 0 <= payload["upper_id"] <= 2**63 - 1
                or type(payload["user_id"]) is not int
                or type(payload["version"]) is not int
                or payload["user_id"] != actor.pk
                or payload["version"] != actor.session_version
                or payload["filters"] != filters
            ):
                raise ValueError
            upper_id = payload["upper_id"]
        except (signing.BadSignature, TypeError, ValueError, KeyError):
            raise ValidationError(
                "Zakres listy jest nieprawidłowy lub wygasł. Wczytaj najnowsze wpisy."
            ) from None
    else:
        upper_id = AuditEvent.objects.aggregate(last=Max("pk"))["last"] or 0
        token = signing.dumps(
            {
                "upper_id": upper_id,
                "filters": filters,
                "user_id": actor.pk,
                "version": actor.session_version,
            },
            salt=SNAPSHOT_SALT,
            compress=True,
        )
    return AuditSelection(filters, upper_id, token)
