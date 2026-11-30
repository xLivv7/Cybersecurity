"""Read-only schema health check, safe to run after applying migrations."""

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connections

from apps.audit.checks import ensure_schema


class Command(BaseCommand):
    help = "Sprawdź ochronę SQL audytu; nie sprawdza dziennych SHA-256."

    def handle(self, *args, **options):
        try:
            ensure_schema(connections["default"])
        except DatabaseError:
            raise CommandError(
                "audit.E001: Brak kompletnej ochrony tabeli audytu. "
                "Zastosuj migracje i sprawdź triggery SQLite; nie resetuj historii."
            ) from None
        self.stdout.write(self.style.SUCCESS("Ochrona tabeli audytu jest kompletna."))
