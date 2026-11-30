"""SQLite transaction boundary coordinates the file lock and every audit row."""

import logging

from django.conf import settings
from django.db import OperationalError
from django.db.backends.sqlite3.base import DatabaseWrapper as SQLiteWrapper

from apps.audit.locking import FileLock

logger = logging.getLogger(__name__)


class DatabaseWrapper(SQLiteWrapper):
    audit_lock = None
    audit_baseline = None
    audit_after_commit = None
    audit_start_signature = None

    def _release_audit_lock(self):
        if self.audit_lock:
            self.audit_lock.release()
        self.audit_lock = self.audit_baseline = self.audit_after_commit = None
        self.audit_start_signature = None

    def _start_transaction_under_autocommit(self):
        from apps.audit.checkpoints import inspect_integrity, maintenance_mode

        try:
            self.audit_lock = FileLock(
                settings.AUDIT_INTEGRITY_DIR,
                self.settings_dict.get("OPTIONS", {}).get("timeout", 5),
            ).acquire()
            super()._start_transaction_under_autocommit()
            tables = {
                row[0]
                for row in self.connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if {
                "audit_auditcheckpoint",
                "audit_auditevent",
            } <= tables and maintenance_mode.get() is None:
                from apps.audit.checkpoints import IntegrityResult

                self.audit_start_signature = self._audit_signature()
                try:
                    self.audit_baseline = inspect_integrity()
                except (ValueError, TypeError, AttributeError, OverflowError):
                    self.audit_baseline = IntegrityResult(
                        "unconfirmed", code="unreadable"
                    )
        except Exception:
            if self.connection and self.connection.in_transaction:
                self.connection.rollback()
            self._release_audit_lock()
            logger.error("audit_transaction_unavailable")
            raise OperationalError("Audit transaction unavailable") from None

    def _commit(self):
        from apps.audit.checkpoints import (
            finish_commit,
            maintenance_mode,
            prepare_commit,
        )

        try:
            manifest = self.audit_after_commit
            tables = {
                row[0]
                for row in self.connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if {
                "audit_auditcheckpoint",
                "audit_auditevent",
            } <= tables and maintenance_mode.get() is None:
                if self._audit_signature() != self.audit_start_signature:
                    manifest = prepare_commit()
            super()._commit()
            if manifest is not None:
                finish_commit(manifest)
        except Exception:
            logger.error("audit_checkpoint_unavailable")
            raise OperationalError("Audit checkpoint unavailable") from None
        finally:
            if self.connection is None or not self.connection.in_transaction:
                self._release_audit_lock()

    def _audit_signature(self):
        # Immutable rows cannot be updated by the application. This only skips
        # checkpoint work for transactions without appended/deleted rows (e.g.
        # session activity); it never establishes or advances trust.
        return tuple(
            self.connection.execute(
                "SELECT MAX(id), COUNT(*) FROM audit_auditevent"
            ).fetchone()
        )

    def _rollback(self):
        try:
            return super()._rollback()
        finally:
            self._release_audit_lock()

    def _close(self):
        try:
            return super()._close()
        finally:
            self._release_audit_lock()
