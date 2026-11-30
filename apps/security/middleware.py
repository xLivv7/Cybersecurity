"""Validate limits before recording activity; all policy reads are current."""

from datetime import datetime, timedelta

from django.conf import settings
from django.contrib import auth
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, transaction
from django.http import Http404, HttpResponse
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.deprecation import MiddlewareMixin

from apps.accounts.backends import password_expired
from apps.audit.access import record_denial, record_hidden_denial
from apps.audit.catalog import Action, Reason, Result, Scope
from apps.audit.recorder import AuditUnavailable, record_event, request_context

from .selectors import get_security_settings
from .services import ChangeReason
from .sessions import CONTEXT_KEY, end_session, get_access


def passive_view(view):
    """Automatic polling endpoints must opt out of extending user activity."""
    view.counts_as_activity = False
    return view


class SecurityContextMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        request.security_private_response = bool(
            getattr(view_func, "requires_security_context", False)
            or request.session.get(CONTEXT_KEY)
        )
        access = get_access(request)
        if access is None:
            if request.user.is_authenticated:
                end_session(request, Reason.SESSION_REVOKED, user=request.user)
            return None
        user, data = access
        policy = get_security_settings()
        now = timezone.now()
        try:
            last_activity = datetime.fromisoformat(data["last_activity"])
            if timezone.is_naive(last_activity) or last_activity > now:
                raise ValueError
            if (now - last_activity) // timedelta(
                minutes=1
            ) >= policy.idle_timeout_minutes:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            end_session(request, Reason.IDLE_EXPIRED, user=user, context=data)
            if request.resolver_match.view_name == "security:session_status":
                return None
            return redirect("accounts:login")
        if data["scope"] == "full" and password_expired(user, policy, now):
            data = {**data, "scope": "limited", "reason": ChangeReason.EXPIRED}
            try:
                with transaction.atomic():
                    record_event(
                        request_context(
                            request, actor=user, target=user, scope=Scope.EXPIRED
                        ),
                        Action.LIMITED_LOGIN,
                        Result.SUCCESS,
                        Reason.ACCEPTED,
                    )
                    auth.logout(request)
                    request.session.cycle_key()
                    rotate_token(request)
                    request.session[CONTEXT_KEY] = data
                    request.session.save()
            except (AuditUnavailable, DatabaseError):
                auth.logout(request)
                return self.process_exception(request, AuditUnavailable())
        # Limited contexts cannot reach future application views accidentally.
        if data["scope"] == "limited" and request.resolver_match.view_name not in (
            "security:password_required",
            "accounts:logout",
            "security:session_status",
        ):
            request.access_user, request.access_context = user, data
            try:
                record_denial(request)
            except AuditUnavailable as error:
                return self.process_exception(request, error)
            return redirect("security:password_required")
        if getattr(
            view_func, "requires_security_context", False
        ) and request.resolver_match.view_name not in (
            "home",
            "audit:verify",
            "accounts:logout",
            "security:session_status",
        ):
            from apps.audit.checkpoints import require_writable

            try:
                with transaction.atomic():
                    require_writable()
            except (AuditUnavailable, DatabaseError):
                return self.process_exception(request, AuditUnavailable())
        if (
            not request.path.startswith(settings.STATIC_URL)
            and getattr(view_func, "counts_as_activity", True)
            and request.method in ("GET", "POST")
        ):
            request.session[CONTEXT_KEY] = {**data, "last_activity": now.isoformat()}
        return None

    def process_exception(self, request, exception):
        try:
            if isinstance(exception, PermissionDenied) and not getattr(
                exception, "audit_recorded", False
            ):
                record_denial(request, fallback=True)
            elif isinstance(exception, Http404):
                record_hidden_denial(request, exception)
        except AuditUnavailable as error:
            exception = error
        if isinstance(exception, AuditUnavailable):
            request.security_private_response = True
            return HttpResponse(
                "Nie można zapisać zdarzenia bezpieczeństwa. Ponów operację.",
                status=503,
                content_type="text/plain; charset=utf-8",
            )
        return None

    def process_response(self, request, response):
        resolved_view = getattr(getattr(request, "resolver_match", None), "func", None)
        if (
            request.path
            in (
                "/login/",
                "/logout/",
                "/password/change/",
                "/password/required/",
                "/session/status/",
            )
            or getattr(request, "security_private_response", False)
            or getattr(resolved_view, "requires_security_context", False)
        ):
            add_never_cache_headers(response)
        return response
