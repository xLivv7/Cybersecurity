from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count

from apps.security.canaries import deliver_signals, endpoint
from apps.security.models import CanarySignal


class Command(BaseCommand):
    help = "Dostarcz oczekujące sygnały Canarytokens lub sprawdź stan kolejki."

    def add_arguments(self, parser):
        parser.add_argument("--status", action="store_true")
        parser.add_argument("--limit", type=int, default=10)

    def handle(self, *args, **options):
        if not options["status"]:
            if not 1 <= options["limit"] <= 100:
                raise CommandError("Limit musi mieścić się w zakresie 1–100.")
            url = endpoint()
            if not url:
                raise CommandError(
                    "Brak poprawnej konfiguracji endpointu HTTPS Canarytokens."
                )
            sent, failed = deliver_signals(url, options["limit"])
            self.stdout.write(f"Wysłane {sent}, nieudane {failed}.")
        counts = dict(
            CanarySignal.objects.values("status")
            .annotate(total=Count("pk"))
            .values_list("status", "total")
        )
        self.stdout.write(
            ", ".join(
                f"{state}={counts.get(state, 0)}"
                for state in CanarySignal.Status.values
            )
        )
