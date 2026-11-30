"""Mark the start of complete auditing without fabricating earlier events."""

from django.db import migrations
from django.utils import timezone


def start_journal(apps, schema_editor):
    Event = apps.get_model("audit", "AuditEvent")
    Event.objects.using(schema_editor.connection.alias).create(
        occurred_at=timezone.now(),
        action="journal_started",
        result="success",
        reason="initialized",
        actor_kind="system",
        actor_label="system",
        ip_status="local",
    )


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = [migrations.RunPython(start_journal, migrations.RunPython.noop)]
