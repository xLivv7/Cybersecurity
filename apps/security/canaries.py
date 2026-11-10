"""Durable Canarytokens delivery using operator configuration."""

from datetime import timedelta
from urllib.parse import urlsplit
from urllib.request import build_opener

from django.conf import settings
from django.db.models import F
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from .captcha import NoRedirect
from .models import CanarySignal

MAX_ATTEMPTS = 3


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
