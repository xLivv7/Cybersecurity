from dataclasses import replace

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit.catalog import Action, Reason, Result
from apps.audit.integration import command_rejections
from apps.audit.recorder import operator_context, record_event
from apps.security.login_keys import login_identity_key
from apps.security.models import CanaryIdentity


class Command(BaseCommand):
    help = "Zarejestruj odrębną tożsamość pułapki logowania."

    def add_arguments(self, parser):
        parser.add_argument("login")

    def handle(self, *args, **options):
        login = options["login"].strip()
        context = replace(
            operator_context(),
            identity_key=login_identity_key(login) if len(login) <= 150 else "",
        )
        with command_rejections(context, Action.CANARY_REGISTERED):
            self.register(login, context)

    def register(self, login, context):
        key = login.casefold()
        if not login or len(login) > 150 or key == "admin":
            raise CommandError("Niedozwolony login pułapki.")
        with transaction.atomic():
            if get_user_model().objects.filter(login_key=key).exists():
                raise CommandError("Login jest już przypisany do konta.")
            CanaryIdentity.objects.get_or_create(login_key=key)
            record_event(
                context, Action.CANARY_REGISTERED, Result.SUCCESS, Reason.OPERATOR
            )
        self.stdout.write("Rezerwacja pułapki zapisana.")
