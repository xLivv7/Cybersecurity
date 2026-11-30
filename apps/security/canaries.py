"""Durable Canarytokens delivery using operator configuration."""

from dataclasses import replace
from datetime import timedelta
from urllib.parse import urlsplit
from urllib.request import build_opener

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.audit.catalog import Action, Reason, Result
from apps.audit.recorder import operator_context, record_event, request_context

from .captcha import NoRedirect
from .login_keys import login_identity_key
from .models import CanaryIdentity, CanarySignal, SecurityEvent

MAX_ATTEMPTS = 3


def record_canary_attempt(login, *, request=None):
    if not CanaryIdentity.objects.filter(login_key=login.casefold()).exists():
        return False
    with transaction.atomic():
        event = SecurityEvent.objects.create(
            category=SecurityEvent.Category.CANARY_USED,
            identity_key=login_identity_key(login),
        )
        CanarySignal.objects.create(event=event)
        context = (
            request_context(request, login=login)
            if request is not None
            else replace(operator_context(), identity_key=login_identity_key(login))
        )
        record_event(context, Action.CANARY_USED, Result.FAILURE, Reason.FORBIDDEN)
    return True


@sensitive_variables()
def endpoint():
    value = settings.CANARY_HTTP_TOKEN_URL
    try:
        url = urlsplit(value)
        if (
            url.scheme == "https"
            and url.hostname in settings.CANARY_ALLOWED_HOSTS
            and url.port in (None, 443)
            and url.username is None
            and url.password is None
            and not url.fragment
            and url.path not in ("", "/")
            and not any(c.isspace() or c == "\\" for c in value)
        ):
            return value
    except ValueError:
        pass
    return None


@sensitive_variables()
def _send(url):
    with build_opener(NoRedirect()).open(url, timeout=5) as response:
        return 200 <= response.status < 300


@sensitive_variables()
def deliver_signals(url, limit):
    now = timezone.now()
    eligible = CanarySignal.objects.filter(
        status__in=(CanarySignal.Status.PENDING, CanarySignal.Status.ERROR),
        attempts__lt=MAX_ATTEMPTS,
        retry_at__lte=now,
    )
    candidates = list(
        eligible.order_by("retry_at", "pk").values_list("pk", "attempts")[:limit]
    )
    sent = failed = 0
    for pk, attempts in candidates:
        # Claim with one write. A stopped worker leaves a retryable error.
        if not eligible.filter(pk=pk, attempts=attempts).update(
            attempts=F("attempts") + 1,
            status=CanarySignal.Status.ERROR,
            retry_at=timezone.now() + timedelta(minutes=1),
        ):
            continue
        try:
            delivered = _send(url)
        except (OSError, ValueError):
            delivered = False
        if delivered:
            sent += CanarySignal.objects.filter(pk=pk, attempts=attempts + 1).update(
                status=CanarySignal.Status.SENT
            )
        else:
            failed += 1
    return sent, failed
