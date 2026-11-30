"""Full-journal checks, followed by one bounded result event."""

import logging
from dataclasses import replace

from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Max

from .catalog import Action, Reason, Result
from .checkpoints import (
    IntegrityResult,
    authenticated_pending,
    inspect_integrity,
    maintenance,
    signed_pending,
    state,
    valid_manifest,
)
from .integrity import daily_manifest
from .models import AuditCheckpoint, AuditEvent
from .recorder import AuditUnavailable, operator_context, record_event

logger = logging.getLogger(__name__)


def verify_journal(*, actor=None, context=None):
    try:
        with maintenance("verify"), transaction.atomic():
            if actor is not None:
                from apps.accounts.services import require_administrator

                require_administrator(actor)
            snapshot = AuditEvent.objects.aggregate(last=Max("pk"), count=Count("pk"))
            try:
                result = inspect_integrity()
            except (ValueError, TypeError, OSError, OverflowError, AttributeError):
                result = IntegrityResult("unconfirmed", code="unreadable")
            result = replace(
                result, snapshot_id=snapshot["last"] or 0, count=snapshot["count"]
            )
            checkpoint = state()
            pending = (
                authenticated_pending(checkpoint) if checkpoint is not None else None
            )
            extend_pending = (
                checkpoint is not None
                and checkpoint.pending is not None
                and valid_manifest(checkpoint.confirmed)
                and pending is not None
                and result.code != "unreadable"
                and daily_manifest() == pending
                and daily_manifest(upper_id=checkpoint.confirmed.get("snapshot_id", 0))
                == checkpoint.confirmed
            )
            metadata = {
                "snapshot_id": result.snapshot_id,
                "count": result.count,
                "status": result.status,
            }
            if result.day:
                metadata["day"] = result.day
            intact = result.status == "intact"
            record_event(
                (context or operator_context())
                if intact
                else operator_context(target=actor),
                Action.INTEGRITY_CHECKED,
                Result.SUCCESS if intact else Result.FAILURE,
                Reason.ACCEPTED
                if intact
                else Reason.INTEGRITY_MISMATCH
                if result.status == "tampered"
                else Reason.INTEGRITY_UNKNOWN,
                metadata=metadata,
            )
            if intact or extend_pending:
                manifest = daily_manifest()
                AuditCheckpoint.objects.filter(pk=1).update(
                    pending=signed_pending(
                        manifest,
                        base=checkpoint.confirmed,
                        initial=bool(extend_pending and checkpoint.pending["initial"]),
                        publications=[*checkpoint.pending["publications"], manifest]
                        if extend_pending
                        else None,
                    )
                )
                if intact:
                    connection.audit_after_commit = manifest
                # For an already pending exact snapshot, add only this known
                # diagnostic to pending; recovery remains an explicit action.
            return replace(result, audit_recorded=True)
    except (
        AuditUnavailable,
        DatabaseError,
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        OverflowError,
    ):
        logger.error("audit_verification_unavailable")
        return IntegrityResult("unconfirmed", code="verification_unavailable")
