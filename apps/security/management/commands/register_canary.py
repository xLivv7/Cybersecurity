from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.security.models import CanaryIdentity


class Command(BaseCommand):
    help = "Zarejestruj odrębną tożsamość pułapki logowania."

    def add_arguments(self, parser):
        parser.add_argument("login")

    def handle(self, *args, **options):
        login = options["login"].strip()
        key = login.casefold()
        if not login or len(login) > 150 or key == "admin":
            raise CommandError("Niedozwolony login pułapki.")
        with transaction.atomic():
            if get_user_model().objects.filter(login_key=key).exists():
                raise CommandError("Login jest już przypisany do konta.")
            CanaryIdentity.objects.get_or_create(login_key=key)
        self.stdout.write("Rezerwacja pułapki zapisana.")
