"""Crash-recognizable DB/file publication, with no automatic trust reset."""

import hashlib
import hmac
import os
import secrets
import tempfile
import time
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
    audit_recorded: bool = False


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
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                break
            except PermissionError as error:
                if getattr(error, "winerror", None) not in {5, 32, 33} or attempt == 5:
                    raise
                time.sleep(0.01 * 2**attempt)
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


def create_recovery_key():
    path = Path(settings.AUDIT_INTEGRITY_DIR) / ".recovery-key"
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(secrets.token_bytes(32))
        handle.flush()
        os.fsync(handle.fileno())
    if os.name != "nt":
        descriptor = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def recovery_key():
    key = (Path(settings.AUDIT_INTEGRITY_DIR) / ".recovery-key").read_bytes()
    if len(key) != 32:
        raise ValueError("Invalid recovery key")
    return key


def signed_pending(manifest, *, base, initial=False, publications=None):
    value = {
        "manifest": manifest,
        "base": hashlib.sha256(json_bytes(base)).hexdigest(),
        "initial": initial,
        "publications": [manifest] if publications is None else publications,
    }
    value["signature"] = hmac.new(
        recovery_key(), b"AUDIT-PENDING-V1\x00" + json_bytes(value), hashlib.sha256
    ).hexdigest()
    return value


def authenticated_pending(checkpoint):
    value = checkpoint.pending
    if (
        type(value) is not dict
        or value.keys() != {"manifest", "base", "initial", "publications", "signature"}
        or not valid_manifest(value["manifest"])
        or type(value["signature"]) is not str
        or type(value["initial"]) is not bool
        or type(value["publications"]) is not list
        or not value["publications"]
        or any(not valid_manifest(item) for item in value["publications"])
        or value["publications"][-1] != value["manifest"]
    ):
        return None
    try:
        expected = signed_pending(
            value["manifest"],
            base=checkpoint.confirmed,
            initial=value["initial"],
            publications=value["publications"],
        )
        return (
            value["manifest"]
            if value["base"] == expected["base"]
            and hmac.compare_digest(value["signature"], expected["signature"])
            else None
        )
    except (OSError, ValueError, TypeError):
        return None


def recoverable_files(checkpoint, pending):
    directory = Path(settings.AUDIT_INTEGRITY_DIR)
    old = checkpoint.confirmed
    initial = checkpoint.pending["initial"]
    allowed_manifests = [old, *checkpoint.pending["publications"]]
    inventory = directory / "inventory.json"
    if inventory.exists():
        if inventory.read_bytes() not in [
            json_bytes(item) + b"\n" for item in allowed_manifests
        ]:
            return False
    elif not initial:
        return False
    expected_names = {day_filename(day) for day in pending["days"]}
    if any(path.name not in expected_names for path in directory.glob("*.sha256.json")):
        return False
    for day in pending["days"]:
        path = directory / day_filename(day)
        if not path.exists():
            if day in old["days"] and not initial:
                return False
            continue
        allowed = [
            json_bytes(item["days"][day]) + b"\n"
            for item in allowed_manifests
            if day in item["days"]
        ]
        if path.read_bytes() not in allowed:
            return False
    return True


def valid_manifest(value):
    if type(value) is not dict or value.keys() != {
        "version",
        "snapshot_id",
        "count",
        "days",
    }:
        return False
    if (
        type(value["version"]) is not int
        or value["version"] != VERSION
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
                or type(item["version"]) is not int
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
    try:
        recovery_key()
    except (OSError, ValueError):
        return IntegrityResult("unconfirmed", **arguments, code="recovery_key")
    directory = Path(settings.AUDIT_INTEGRITY_DIR)
    try:
        for day, item in sorted(expected["days"].items()):
            try:
                actual_file = (directory / day_filename(day)).read_bytes()
            except OSError:
                return IntegrityResult(
                    "unconfirmed", **arguments, day=day, code="missing_day_file"
                )
            if actual_file != json_bytes(item) + b"\n":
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

    AuditCheckpoint.objects.filter(pk=1).update(
        pending=signed_pending(actual, base=checkpoint.confirmed)
    )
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
        key_path = Path(settings.AUDIT_INTEGRITY_DIR) / ".recovery-key"
        if not key_path.exists():
            create_recovery_key()
        AuditCheckpoint.objects.create(
            pk=1,
            confirmed=manifest,
            pending=signed_pending(manifest, base=manifest, initial=True),
        )
        # Hold the same file lock through commit AND publication.
        connection.audit_after_commit = manifest


def recover():
    if connection.in_atomic_block:
        raise ValueError("Recovery requires an outer transaction")
    with maintenance("recover"), transaction.atomic():
        checkpoint = state()
        pending = authenticated_pending(checkpoint) if checkpoint is not None else None
        if pending is None:
            raise ValueError("No valid pending checkpoint")
        if daily_manifest() != pending:
            raise ValueError("Pending snapshot differs from the database")
        # Recompute the protected old prefix, even if some files were replaced
        # before a crash. Never bless an unrelated current database snapshot.
        old = checkpoint.confirmed
        if (
            not valid_manifest(old)
            or daily_manifest(upper_id=old["snapshot_id"]) != old
        ):
            raise ValueError("Protected prefix differs")
        if not recoverable_files(checkpoint, pending):
            raise ValueError("Files do not match the authenticated old/new publication")
        connection.audit_after_commit = pending
