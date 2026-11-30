import json
from dataclasses import asdict

from django.core.management.base import BaseCommand, CommandError

from apps.audit.verification import verify_journal


class Command(BaseCommand):
    help = "Sprawdź cały dziennik i inwentarz, po czym zapisz systemowy wynik kontroli."

    def handle(self, *args, **options):
        result = verify_journal()
        self.stdout.write(
            json.dumps(asdict(result), ensure_ascii=False, sort_keys=True)
        )
        if result.status != "intact":
            raise CommandError(
                "Integralność niepotwierdzona lub wykryto ingerencję; zachowaj dane i pliki."
            )
