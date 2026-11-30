from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from apps.audit.checkpoints import recover


class Command(BaseCommand):
    help = "Opublikuj wyłącznie dokładny, trwały pending zgodny z bazą i chronionym prefiksem."

    def handle(self, *args, **options):
        try:
            recover()
        except (ValueError, OSError, DatabaseError):
            raise CommandError(
                "Nie potwierdzono pending. Zachowaj bazę i pliki; nie przeliczaj nowej bazy zaufania."
            ) from None
        self.stdout.write("Odtworzono dokładny oczekujący checkpoint audytu.")
