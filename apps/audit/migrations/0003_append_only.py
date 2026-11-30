"""SQLite is authoritative even when a caller bypasses the ORM guards."""

from django.db import migrations

UPDATE_TRIGGER = """
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_auditevent
BEGIN SELECT RAISE(ABORT, 'audit_append_only'); END;
"""
DELETE_TRIGGER = """
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_auditevent
BEGIN SELECT RAISE(ABORT, 'audit_append_only'); END;
"""
INSERT_TRIGGER = """
CREATE TRIGGER audit_no_replace BEFORE INSERT ON audit_auditevent
WHEN NEW.id != -1 AND NEW.id <= COALESCE((SELECT MAX(id) FROM audit_auditevent), 0)
BEGIN SELECT RAISE(ABORT, 'audit_append_only'); END;
"""


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_journal_start")]
    operations = [
        migrations.AlterModelOptions(
            name="auditevent",
            options={
                "ordering": ["-occurred_at", "-id"],
                "base_manager_name": "objects",
                "default_manager_name": "objects",
            },
        ),
        migrations.RunSQL(UPDATE_TRIGGER, "DROP TRIGGER IF EXISTS audit_no_update;"),
        migrations.RunSQL(DELETE_TRIGGER, "DROP TRIGGER IF EXISTS audit_no_delete;"),
        migrations.RunSQL(INSERT_TRIGGER, "DROP TRIGGER IF EXISTS audit_no_replace;"),
    ]
