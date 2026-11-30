"""Full-session ADMIN audit views; reading the journal is itself audited."""

from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.paginator import InvalidPage, Paginator
from django.db import transaction
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.accounts.admin_views import administrator_required

from .catalog import Action, Reason, Result
from .forms import AuditFilterForm
from .presentation import metadata_text
from .recorder import record_event, request_context
from .selectors import PAGE_SIZE, select_audit


def audit_context(request):
    return request_context(request, actor=request.access_user, scope="full")


def list_page(request, form, *, selection=None, page=None, rows=None, status=200):
    links = {}
    if page and selection:
        for name, number in [
            ("previous", page.previous_page_number() if page.has_previous() else None),
            ("next", page.next_page_number() if page.has_next() else None),
        ]:
            if number:
                links[name] = "?" + urlencode(
                    {
                        **selection.query_parameters(),
                        "snapshot": selection.token,
                        "page": number,
                    }
                )
    return render(
        request,
        "audit/list.html",
        {
            "form": form,
            "selection": selection,
            "page_obj": page,
            "rows": rows or [],
            "links": links,
        },
        status=status,
    )


@administrator_required
@require_GET
def journal_list(request):
    form = AuditFilterForm(request.GET)
    if not form.is_valid():
        record_event(
            audit_context(request),
            Action.JOURNAL_VIEWED,
            Result.FAILURE,
            Reason.FORM_INVALID,
        )
        return list_page(request, form, status=400)
    try:
        with transaction.atomic():
            selection = select_audit(form.cleaned_data, request.access_user)
            paginator = Paginator(selection.queryset(), PAGE_SIZE)
            page = paginator.page(form.cleaned_data.get("page") or 1)
            rows = [
                {"event": event, "metadata": metadata_text(event)}
                for event in page.object_list
            ]
            record_event(
                audit_context(request),
                Action.JOURNAL_VIEWED,
                Result.SUCCESS,
                Reason.ACCEPTED,
                metadata=selection.audit_metadata(paginator.count),
            )
    except (ValidationError, InvalidPage) as error:
        from .recorder import AuditUnavailable

        if isinstance(error, AuditUnavailable):
            raise
        form.add_error(
            None, "Zakres listy jest nieprawidłowy lub wygasł. Wczytaj najnowsze wpisy."
        )
        record_event(
            audit_context(request),
            Action.JOURNAL_VIEWED,
            Result.FAILURE,
            Reason.FORM_INVALID,
        )
        return list_page(request, form, status=400)
    return list_page(request, form, selection=selection, page=page, rows=rows)
