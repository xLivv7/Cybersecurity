"""Crash-recognizable DB/file publication, with no automatic trust reset."""

import os
import tempfile
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import connection, transaction

from .integrity import VERSION, daily_manifest, day_filename, json_bytes

maintenance_mode = ContextVar("audit_maintenance_mode", default=None)


@contextmanager
def maintenance(purpose):
    if purpose not in {"initialize", "recover", "verify"}:
        raise ValueError("Invalid maintenance purpose")
    token = maintenance_mode.set(purpose)
    try:
        yield
    finally:
        maintenance_mode.reset(token)


@dataclass(frozen=True)
class IntegrityResult:
    status: str
    snapshot_id: int = 0
    count: int = 0
    day: str = ""
    code: str = ""


def state():
    from .models import AuditCheckpoint

    return AuditCheckpoint.objects.filter(pk=1).first()


def atomic_file(path, value):
    path = Path(path)
    descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(json_bytes(value) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        if os.name != "nt":
            descriptor = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def publish(manifest):
    directory = Path(settings.AUDIT_INTEGRITY_DIR)
    for day, checkpoint in sorted(manifest["days"].items()):
        path = directory / day_filename(day)
        expected = json_bytes(checkpoint) + b"\n"
        if not path.exists() or path.read_bytes() != expected:
            atomic_file(path, checkpoint)
    # Inventory is the last publication; pending survives any earlier failure.
    atomic_file(directory / "inventory.json", manifest)


def valid_manifest(value):
    if type(value) is not dict or value.keys() != {
        "version",
        "snapshot_id",
        "count",
        "days",
    }:
        return False
    if (
        value["version"] != VERSION
        or any(
            type(value[key]) is not int or value[key] < 0
            for key in ("snapshot_id", "count")
        )
        or type(value["days"]) is not dict
    ):
        return False
    try:
        for day, item in value["days"].items():
            day_filename(day)
            if (
                type(item) is not dict
                or item.keys() != {"version", "day", "count", "last_id", "sha256"}
                or item["version"] != VERSION
                or item["day"] != day
            ):
                return False
            if any(
                type(item[key]) is not int or item[key] <= 0
                for key in ("count", "last_id")
            ):
                return False
            digest = item["sha256"]
            if (
                type(digest) is not str
                or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)
            ):
                return False
        return (
            sum(item["count"] for item in value["days"].values()) == value["count"]
            and max((item["last_id"] for item in value["days"].values()), default=0)
            == value["snapshot_id"]
        )
    except (ValueError, TypeError):
        return False


def inspect_integrity(*, prefix=False):
    checkpoint = state()
    if checkpoint is None or not valid_manifest(checkpoint.confirmed):
        return IntegrityResult("unconfirmed", code="no_baseline")
    expected = checkpoint.confirmed
    arguments = {"snapshot_id": expected["snapshot_id"], "count": expected["count"]}
    actual = daily_manifest(
        upper_id=expected["snapshot_id"]
        if prefix or checkpoint.pending is not None
        else None
    )
    if actual != expected:
        day = next(
            (
                day
                for day in sorted(set(actual["days"]) | set(expected["days"]))
                if actual["days"].get(day) != expected["days"].get(day)
            ),
            "",
        )
        return IntegrityResult("tampered", **arguments, day=day, code="data_mismatch")
    if checkpoint.pending is not None:
        return IntegrityResult("unconfirmed", **arguments, code="pending")
    directory = Path(settings.AUDIT_INTEGRITY_DIR)
    try:
        for day, item in sorted(expected["days"].items()):
            if (directory / day_filename(day)).read_bytes() != json_bytes(item) + b"\n":
                return IntegrityResult(
                    "unconfirmed", **arguments, day=day, code="day_file"
                )
        if (directory / "inventory.json").read_bytes() != json_bytes(expected) + b"\n":
            return IntegrityResult("unconfirmed", **arguments, code="inventory")
        if {p.name for p in directory.glob("*.sha256.json")} != {
            day_filename(day) for day in expected["days"]
        }:
            return IntegrityResult("unconfirmed", **arguments, code="extra_file")
    except OSError:
        return IntegrityResult("unconfirmed", **arguments, code="missing_file")
    return IntegrityResult("intact", **arguments)


def require_writable():
    if maintenance_mode.get() == "verify":
        return
    baseline = getattr(connection, "audit_baseline", None)
    # The outer backend BEGIN checked the complete committed history. New rows
    # in this same transaction are allowed; a rollback still removes all of them.
    result = baseline if baseline is not None else inspect_integrity(prefix=True)
    if result.status != "intact":
        from .recorder import AuditUnavailable

        raise AuditUnavailable()


def prepare_commit():
    checkpoint = state()
    if checkpoint is None:
        return None  # migrate / explicit first bootstrap; recorder still refuses.
    actual = daily_manifest()
    if actual == getattr(connection, "audit_start_manifest", None):
        return None
    if actual == checkpoint.confirmed:
        return None
    baseline = getattr(connection, "audit_baseline", None)
    if (
        baseline is None
        or baseline.status != "intact"
        or inspect_integrity(prefix=True).status != "intact"
    ):
        raise ValueError("Audit baseline not intact")
    from .models import AuditCheckpoint

    AuditCheckpoint.objects.filter(pk=1).update(pending=actual)
    return actual


def finish_commit(manifest):
    publish(manifest)
    # SQLite is now in autocommit, although Django has not flipped its flag yet.
    # A single statement atomically confirms the published manifest and pending.
    connection.connection.execute(
        "UPDATE audit_auditcheckpoint SET confirmed = ?, pending = NULL WHERE id = 1",
        [json_bytes(manifest).decode("utf-8")],
    )


def initialize():
    from .models import AuditCheckpoint

    if connection.in_atomic_block:
        raise ValueError("Initialization requires an outer transaction")
    with maintenance("initialize"), transaction.atomic():
        if (
            state() is not None
            or (Path(settings.AUDIT_INTEGRITY_DIR) / "inventory.json").exists()
            or list(Path(settings.AUDIT_INTEGRITY_DIR).glob("*.sha256.json"))
        ):
            raise ValueError("Baseline already exists; use recovery for pending")
        manifest = daily_manifest()
        AuditCheckpoint.objects.create(pk=1, confirmed=manifest, pending=manifest)
        # Hold the same file lock through commit AND publication.
        connection.audit_after_commit = manifest


def recover():
    if connection.in_atomic_block:
        raise ValueError("Recovery requires an outer transaction")
    with maintenance("recover"), transaction.atomic():
        checkpoint = state()
        if (
            checkpoint is None
            or checkpoint.pending is None
            or not valid_manifest(checkpoint.pending)
        ):
            raise ValueError("No valid pending checkpoint")
        if daily_manifest() != checkpoint.pending:
            raise ValueError("Pending snapshot differs from the database")
        # Recompute the protected old prefix, even if some files were replaced
        # before a crash. Never bless an unrelated current database snapshot.
        old = checkpoint.confirmed
        if (
            not valid_manifest(old)
            or daily_manifest(upper_id=old["snapshot_id"]) != old
        ):
            raise ValueError("Protected prefix differs")
        connection.audit_after_commit = checkpoint.pending
