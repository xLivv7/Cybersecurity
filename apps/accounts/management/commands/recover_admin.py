"""Recovery requires local operator access and explicit confirmation."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.views.decorators.debug import sensitive_variables

from apps.accounts.models import User
from apps.audit.catalog import Action, Reason, Result
from apps.audit.integration import command_rejections
from apps.audit.recorder import operator_context, record_event
from apps.security.services import (
    issue_temporary_credential,
    prepare_temporary_credential,
)


class Command(BaseCommand):
    help = "Odzyskaj ADMIN: unieważnij sesje i wydaj hasło ważne 4 godziny."

    @sensitive_variables()
    def handle(self, *args, **options):
        context = operator_context(
            target=User.objects.filter(login_key="admin").first()
        )
        with command_rejections(context, Action.ADMIN_RECOVERED):
            self.recover()

    @sensitive_variables()
    def recover(self):
        user = User.objects.filter(login_key="admin").first()
        if user is None:
            raise CommandError("Najpierw wykonaj init_admin.")
        if (
            input("Wpisz ADMIN, aby potwierdzić reset i unieważnienie sesji: ").strip()
            != "ADMIN"
        ):
            raise CommandError("Anulowano odzyskiwanie.")
        context = operator_context(target=user)
        prepared = prepare_temporary_credential()
        with transaction.atomic():
            issued = issue_temporary_credential(
                user.pk, _prepared=prepared, audit_context=context
            )
            record_event(
                context, Action.ADMIN_RECOVERED, Result.SUCCESS, Reason.OPERATOR
            )
        self.stdout.write(
            f"Hasło tymczasowe ADMIN (4 godziny, pokazane jeden raz): {issued.secret}"
        )
