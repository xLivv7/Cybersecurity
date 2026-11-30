"""Bounded Siteverify validation and atomic single-use token redemption."""

import hashlib
import json
from datetime import datetime, timedelta
from enum import StrEnum
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.db import OperationalError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from .models import CaptchaRedemption

TOKEN_FIELD = "cf-turnstile-response"
CAPTCHA_ERROR = (
    "Weryfikacja CAPTCHA nie powiodła się. Wykonaj nowe wyzwanie i spróbuj ponownie."
)
CONFIG_ERROR = (
    "Weryfikacja CAPTCHA jest niedostępna. Sprawdź konfigurację lub spróbuj później."
)
ACTIONS = frozenset({"login", "password_change", "password_required"})


class Verdict(StrEnum):
    ACCEPTED = "accepted"
    INVALID = "invalid"
    UNAVAILABLE = "unavailable"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configured(hostname):
    return bool(
        settings.TURNSTILE_SITE_KEY
        and settings.TURNSTILE_SECRET_KEY
        and hostname in settings.TURNSTILE_ALLOWED_HOSTNAMES
    )


def widget_context(request, action):
    host = urlsplit("//" + request.get_host()).hostname
    return {
        "captcha_action": action,
        "captcha_site_key": settings.TURNSTILE_SITE_KEY if configured(host) else "",
        "captcha_config_error": CONFIG_ERROR,
    }


@sensitive_variables()
def _siteverify(token):
    body = urlencode(
        {"secret": settings.TURNSTILE_SECRET_KEY, "response": token}
    ).encode()
    request = Request(
        "https://challenges.cloudflare.com/turnstile/v0/siteverify",
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with build_opener(NoRedirect()).open(request, timeout=5) as response:
        if response.status != 200:
            return None
        raw = response.read(16385)
    return json.loads(raw) if len(raw) <= 16384 else None


@sensitive_variables()
def token_verdict(token, *, action, hostname):
    if action not in ACTIONS or not configured(hostname):
        return Verdict.UNAVAILABLE
    if not isinstance(token, str) or not 0 < len(token) <= 2048:
        return Verdict.INVALID
    try:
        digest = hashlib.sha256(token.encode()).hexdigest()
        if CaptchaRedemption.objects.filter(token_digest=digest).exists():
            return Verdict.INVALID
        result = _siteverify(token)
        if not isinstance(result, dict) or type(result.get("success")) is not bool:
            return Verdict.UNAVAILABLE
        codes = result.get("error-codes", [])
        if isinstance(codes, list) and any(
            code in {"internal-error", "missing-input-secret", "invalid-input-secret"}
            for code in codes
            if isinstance(code, str)
        ):
            return Verdict.UNAVAILABLE
        if (
            not isinstance(result, dict)
            or result.get("success") is not True
            or result.get("hostname") != hostname
            or result.get("action") != action
            or not isinstance(result.get("challenge_ts"), str)
        ):
            return Verdict.INVALID
        issued = datetime.fromisoformat(result["challenge_ts"])
        now = timezone.now()
        if timezone.is_naive(issued) or not issued <= now < issued + timedelta(
            seconds=300
        ):
            return Verdict.INVALID
        with transaction.atomic():
            now = timezone.now()
            if not issued <= now < issued + timedelta(seconds=300):
                return Verdict.INVALID
            CaptchaRedemption.objects.filter(expires_at__lte=now).delete()
            _, created = CaptchaRedemption.objects.get_or_create(
                token_digest=digest,
                defaults={"expires_at": issued + timedelta(seconds=300)},
            )
        return Verdict.ACCEPTED if created else Verdict.INVALID
    except (
        URLError,
        OSError,
        ValueError,
        TypeError,
        OverflowError,
        RecursionError,
        OperationalError,
    ):
        return Verdict.UNAVAILABLE


@sensitive_variables()
def validate_token(token, *, action, hostname):
    return token_verdict(token, action=action, hostname=hostname) == Verdict.ACCEPTED


@sensitive_variables()
def validate_request(request, action):
    tokens = request.POST.getlist(TOKEN_FIELD)
    host = urlsplit("//" + request.get_host()).hostname
    if action not in ACTIONS or not configured(host):
        verdict = Verdict.UNAVAILABLE
    else:
        verdict = (
            token_verdict(tokens[0], action=action, hostname=host)
            if len(tokens) == 1
            else Verdict.INVALID
        )
    request.captcha_verdict = verdict
    return verdict == Verdict.ACCEPTED
