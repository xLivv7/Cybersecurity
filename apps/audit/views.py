"""Full-session ADMIN audit views; reading the journal is itself audited."""

import logging
from functools import wraps
from urllib.parse import urlencode

from django.core.exceptions import ValidationError
from django.core.paginator import InvalidPage, Paginator
from django.db import DatabaseError, transaction
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.admin_views import administrator_required

from .catalog import Action, Reason, Result
from .export import EXPORT_LIMIT, ExportLimitExceeded, csv_content
from .forms import AlertPageForm, AuditFilterForm
from .presentation import metadata_text
from .recorder import AuditUnavailable, record_event, request_context
from .selectors import PAGE_SIZE, select_audit

logger = logging.getLogger(__name__)


def storage_errors(view):
    @wraps(view)
    def guarded(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except DatabaseError:
            logger.error("audit_read_failed")
            raise AuditUnavailable() from None

    return guarded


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
            "export_parameters": {
                **selection.query_parameters(),
                "snapshot": selection.token,
            }
            if selection
            else {},
        },
        status=status,
    )


@administrator_required
@require_GET
@storage_errors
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


@administrator_required
@require_POST
@storage_errors
def journal_export(request):
    form = AuditFilterForm(request.POST)
    if form.is_valid() and not form.cleaned_data["snapshot"]:
        form.add_error("snapshot", "Najpierw otwórz listę i wybierz zakres eksportu.")
    if form.errors:
        record_event(
            audit_context(request),
            Action.JOURNAL_EXPORTED,
            Result.FAILURE,
            Reason.FORM_INVALID,
        )
        return list_page(request, form, status=400)
    selection = None
    try:
        with transaction.atomic():
            selection = select_audit(form.cleaned_data, request.access_user)
            records = selection.queryset()
            count = records.count()
            if count > EXPORT_LIMIT:
                raise ExportLimitExceeded()
            content = csv_content(records.iterator(chunk_size=500))
            record_event(
                audit_context(request),
                Action.JOURNAL_EXPORTED,
                Result.SUCCESS,
                Reason.ACCEPTED,
                metadata=selection.audit_metadata(count),
            )
    except AuditUnavailable:
        raise
    except ValidationError as error:
        limit = isinstance(error, ExportLimitExceeded)
        form.add_error(
            None,
            error
            if limit
            else "Zakres eksportu jest nieprawidłowy lub wygasł. Wczytaj najnowsze wpisy.",
        )
        record_event(
            audit_context(request),
            Action.JOURNAL_EXPORTED,
            Result.FAILURE,
            Reason.VALIDATION_REJECTED if limit else Reason.FORM_INVALID,
            metadata=selection.audit_metadata(count) if limit and selection else None,
        )
        return list_page(request, form, status=400)
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="audit-{selection.upper_id}.csv"'
    )
    response["X-Audit-Snapshot-ID"] = str(selection.upper_id)
    add_never_cache_headers(response)
    return response


@administrator_required
@require_POST
def journal_verify(request):
    from .verification import verify_journal

    result = verify_journal(actor=request.access_user, context=audit_context(request))
    return render(request, "audit/integrity.html", {"integrity": result})


@administrator_required
@require_GET
@storage_errors
def alert_list(request):
    from .alerts import load_alerts

    form = AlertPageForm(request.GET)
    if form.is_valid():
        try:
            data = load_alerts(
                request.access_user,
                audit_context(request),
                snapshot=form.cleaned_data["snapshot"],
                page=form.cleaned_data["page"] or 1,
            )
        except AuditUnavailable:
            raise
        except (ValidationError, InvalidPage):
            form.add_error(
                None,
                "Zakres alertów jest nieprawidłowy lub wygasł. Wczytaj najnowsze alerty.",
            )
        else:
            return render(request, "audit/alerts.html", {"form": form, **data})
    record_event(
        audit_context(request),
        Action.JOURNAL_VIEWED,
        Result.FAILURE,
        Reason.FORM_INVALID,
    )
    return render(request, "audit/alerts.html", {"form": form}, status=400)
