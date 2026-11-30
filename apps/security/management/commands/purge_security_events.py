"""Operator retention with preview and preservation of undelivered incidents."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.security.models import CaptchaRedemption, SecurityEvent


class Command(BaseCommand):
    help = (
        "Retencja 7 dni: incydenty pomocnicze modułu 2 i wygasłe skróty CAPTCHA. "
        "Nie usuwa trwałego dziennika audytu ani plików integralności."
    )

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true")

    def handle(self, *args, **options):
        with transaction.atomic():
            now = timezone.now()
            events = SecurityEvent.objects.filter(
                created_at__lt=now - timedelta(days=7)
            ).filter(Q(canarysignal__isnull=True) | Q(canarysignal__status="sent"))
            tokens = CaptchaRedemption.objects.filter(expires_at__lte=now)
            event_count, token_count = events.count(), tokens.count()
            if options["execute"]:
                events.delete()
                tokens.delete()
        mode = "Usunięto" if options["execute"] else "Podgląd, bez usuwania"
        self.stdout.write(f"{mode}: zdarzenia={event_count}, CAPTCHA={token_count}.")
