"""Authentication, protected dashboard and POST-only logout endpoints."""

from math import ceil

from django.contrib import auth
from django.core.exceptions import ValidationError
from django.db import transaction
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from apps.audit.catalog import Action, Reason, Result
from apps.audit.integration import login_context
from apps.audit.recorder import AuditUnavailable, record_event, request_context
from apps.security import captcha
from apps.security.canaries import record_canary_attempt
from apps.security.login_keys import login_identity_key
from apps.security.login_limits import attempt_login, get_login_gate, record_login_gate
from apps.security.models import SecurityEvent
from apps.security.sessions import access_required, end_session, get_access

from .backends import LOGIN_ERROR
from .forms import LoginForm


def _login_context(request, form):
    context = {"form": form, **captcha.widget_context(request, "login")}
    login = getattr(form, "cleaned_data", {}).get("login")
    deadline = get_login_gate(request, login).blocked_until if login else None
    if deadline is not None:
        seconds = max(0, ceil((deadline - timezone.now()).total_seconds()))
        context.update(
            login_block_seconds=seconds,
            login_block_time=f"{seconds // 60}:{seconds % 60:02d}",
        )
    return context


@sensitive_post_parameters("password", "cf-turnstile-response", "website")
@sensitive_variables()
@require_http_methods(["GET", "POST"])
def login_view(request):
    access = get_access(request)
    if access is not None:
        return redirect(
            "home" if access[1]["scope"] == "full" else "security:password_required"
        )
    form = LoginForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        # Django bounds the request body. Form cleaning bounds the login itself.
        form.full_clean()
        login = form.cleaned_data.get("login")
        if login and record_canary_attempt(login, request=request):
            form.add_error(None, LOGIN_ERROR)
            return render(
                request,
                "accounts/login.html",
                {"form": form, **captcha.widget_context(request, "login")},
            )
    if request.method == "POST" and form.is_valid():
        login = form.cleaned_data["login"]
        if form.cleaned_data["website"]:
            with transaction.atomic():
                SecurityEvent.objects.create(
                    category="honeypot", identity_key=login_identity_key(login)
                )
                record_event(
                    login_context(request, login),
                    Action.HONEYPOT,
                    Result.FAILURE,
                    Reason.HONEYPOT,
                )
            form.add_error(None, LOGIN_ERROR)
            return render(request, "accounts/login.html", _login_context(request, form))
        gate = get_login_gate(request, login)
        if gate.blocked_until is not None or gate.invalid_address:
            record_login_gate(request, login, gate)
            form.add_error(None, LOGIN_ERROR)
            return render(request, "accounts/login.html", _login_context(request, form))
        if not captcha.validate_request(request, "login"):
            with transaction.atomic():
                SecurityEvent.objects.create(
                    category="captcha_rejected", identity_key=login_identity_key(login)
                )
                record_event(
                    login_context(request, login),
                    Action.CAPTCHA_REJECTED,
                    Result.FAILURE,
                    Reason.CAPTCHA_UNAVAILABLE
                    if getattr(request, "captcha_verdict", None) == "unavailable"
                    else Reason.CAPTCHA_INVALID,
                )
            form.add_error(None, captcha.CAPTCHA_ERROR)
            return render(request, "accounts/login.html", _login_context(request, form))
        try:
            attempt = attempt_login(
                request, form.cleaned_data["login"], form.cleaned_data["password"]
            )
        except AuditUnavailable as error:
            auth.logout(request)
            form.add_error(None, error)
        except ValidationError:
            auth.logout(request)
            record_event(
                login_context(request, login),
                Action.LOGIN,
                Result.FAILURE,
                Reason.CONFLICT,
            )
            form.add_error(None, LOGIN_ERROR)
        else:
            context = attempt.context
            if context is None:
                form.add_error(None, LOGIN_ERROR)
                return render(
                    request, "accounts/login.html", _login_context(request, form)
                )
            next_url = request.GET.get("next", "")
            if (
                context["scope"] == "full"
                and next_url.startswith("/")
                and not next_url.startswith("//")
                and url_has_allowed_host_and_scheme(
                    next_url, {request.get_host()}, require_https=request.is_secure()
                )
            ):
                return redirect(next_url)
            return redirect(
                "home" if context["scope"] == "full" else "security:password_required"
            )
    elif request.method == "POST":
        record_event(
            request_context(request, login=form.cleaned_data.get("login")),
            Action.LOGIN,
            Result.FAILURE,
            Reason.FORM_INVALID,
        )
    return render(request, "accounts/login.html", _login_context(request, form))


@access_required("full")
@require_http_methods(["GET"])
def dashboard(request):
    from apps.documents.policies import can
    from apps.documents.selectors import visible_documents
    from apps.security.selectors import get_security_settings

    alert_preview = None
    if request.access_user.role == "ADMIN":
        from django.db import DatabaseError

        from apps.audit.alerts import load_alerts

        try:
            alert_preview = load_alerts(
                request.access_user,
                request_context(request, actor=request.access_user, scope="full"),
                per_page=3,
            )
        except (AuditUnavailable, DatabaseError):
            pass
    return render(
        request,
        "accounts/dashboard.html",
        {
            "account": request.access_user,
            "alert_preview": alert_preview,
            "document_count": visible_documents(request.access_user).count(),
            "can_create": can(request.access_user, "create"),
            "policy": get_security_settings(),
        },
    )


@require_POST
def logout_view(request):
    end_session(request, Reason.EXPLICIT_LOGOUT, explicit=True)
    rotate_token(request)
    return redirect("/login/?logged_out=1")
