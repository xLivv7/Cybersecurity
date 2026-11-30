from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from apps.audit.checkpoints import initialize


class Command(BaseCommand):
    help = "Jednorazowo przyjmij zweryfikowaną historię jako początkową bazę zaufania."

    def add_arguments(self, parser):
        parser.add_argument("--trust-current-history", action="store_true")

    def handle(self, *args, **options):
        if not options["trust_current_history"]:
            raise CommandError(
                "Wymagane jawne --trust-current-history po kontroli historii i kopii."
            )
        try:
            initialize()
        except (ValueError, OSError, DatabaseError):
            raise CommandError(
                "Nie zainicjalizowano integralności. Sprawdź istniejącą bazę zaufania, pliki i pending; nie resetuj historii."
            ) from None
        self.stdout.write("Zainicjalizowano dzienne sumy i inwentarz audytu.")
