"""Run a bounded bot demonstration against a disposable local Django instance."""

import argparse
import json
import os
import secrets
import sys
import tempfile
import threading
import time
from datetime import timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    ProxyHandler,
    Request,
    build_opener,
)
from wsgiref.simple_server import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[1]


class StopRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


class LocalBrowser:
    """One bounded cookie session, restricted to the server's numeric loopback."""

    def __init__(self, base_url, interval):
        target = urlsplit(base_url)
        if target.scheme != "http" or target.hostname != "127.0.0.1":
            raise ValueError("Cel musi wskazywać lokalną instancję laboratorium.")
        self.base_url = base_url
        self.interval = interval
        self.cookies = CookieJar()
        self.opener = build_opener(
            ProxyHandler({}), StopRedirects(), HTTPCookieProcessor(self.cookies)
        )
        self.requests = 0
        self.last_request = 0

    def request(self, fields=None, *, csrf=True):
        if self.requests >= 40:
            raise RuntimeError("Osiągnięto limit 40 żądań.")
        time.sleep(max(0, self.interval - (time.monotonic() - self.last_request)))
        self.last_request = time.monotonic()
        self.requests += 1
        headers = {}
        body = None
        if fields is not None:
            body = urlencode(fields).encode()
            if csrf:
                headers["X-CSRFToken"] = next(
                    cookie.value
                    for cookie in self.cookies
                    if cookie.name == "csrftoken"
                )
        request = Request(self.base_url + "/login/", data=body, headers=headers)
        try:
            response = self.opener.open(request, timeout=3)
        except HTTPError as error:
            response = error
        with response:
            raw = response.read(1_048_577)
            if len(raw) > 1_048_576:
                raise RuntimeError("Odpowiedź przekroczyła limit rozmiaru.")
            return response.code, raw.decode("utf-8"), response.headers.get("Location")


def run_scenarios(
    browser, attempts, now, advance, issue_token, password, ip_protection
):
    from apps.security.captcha import CAPTCHA_ERROR
    from apps.security.login_keys import login_identity_key
    from apps.security.models import (
        CanarySignal,
        IPAttemptState,
        LoginAttemptState,
        SecurityEvent,
    )
    from apps.security.selectors import get_security_settings

    rows = []

    def counter(login):
        state = LoginAttemptState.objects.filter(
            identity_key=login_identity_key(login)
        ).first()
        return state.failure_count if state else 0

    def submit(
        name,
        fields,
        expected,
        expected_events,
        expected_count,
        *,
        csrf=True,
        expected_ip_count=None,
    ):
        previous = (
            SecurityEvent.objects.order_by("-pk").values_list("pk", flat=True).first()
            or 0
        )
        status, body, location = browser.request(fields, csrf=csrf)
        events = list(
            SecurityEvent.objects.filter(pk__gt=previous).values_list(
                "category", flat=True
            )
        )
        state = LoginAttemptState.objects.filter(
            identity_key=login_identity_key(fields["login"])
        ).first()
        ip_state = IPAttemptState.objects.first()
        ip_count = ip_state.failure_count if ip_state else 0
        actual = events[-1] if events else "unclassified"
        if status == 403:
            actual = "csrf"
        elif status == 302 and location == "/":
            actual = "authenticated"
        elif (
            not events
            and ip_state
            and ip_state.blocked_until
            and ip_state.blocked_until > now()
        ):
            actual = "active_ip_lock"
        elif (
            not events and state and state.blocked_until and state.blocked_until > now()
        ):
            actual = "active_lock"
        label = "odmowa logowania"
        if CAPTCHA_ERROR in body:
            label = "odmowa CAPTCHA"
        elif status == 403:
            label = "odmowa CSRF"
        elif status == 302:
            label = "przekierowanie po poprawnym logowaniu"
        passed = (
            actual == expected
            and events == expected_events
            and counter(fields["login"]) == expected_count
            and (expected_ip_count is None or ip_count == expected_ip_count)
            and status
            == (
                302
                if expected == "authenticated"
                else 403
                if expected == "csrf"
                else 200
            )
        )
        rows.append(
            {
                "scenario": name,
                "expected_layer": expected,
                "actual_layer": actual,
                "http_status": status,
                "response": label,
                "events": events,
                "failure_count": counter(fields["login"]),
                "ip_failure_count": ip_count,
                "result": "PASS" if passed else "FAIL",
            }
        )

    browser.request()
    wrong = {"login": "e11-bot-account", "password": "synthetic-wrong-password"}
    submit("csrf", wrong, "csrf", [], 0, csrf=False)
    submit("honeypot", {**wrong, "website": "bot"}, "honeypot", ["honeypot"], 0)
    submit("missing_token", wrong, "captcha_rejected", ["captcha_rejected"], 0)
    submit(
        "invalid_token",
        {**wrong, "cf-turnstile-response": "invalid"},
        "captcha_rejected",
        ["captcha_rejected"],
        0,
    )
    token = issue_token()
    submit(
        "replay_first_use",
        {**wrong, "cf-turnstile-response": token},
        "credential_failure",
        ["credential_failure"],
        1,
    )
    submit(
        "replay_second_use",
        {**wrong, "cf-turnstile-response": token},
        "captcha_rejected",
        ["captcha_rejected"],
        1,
    )

    # Reset fixture state before the separate threshold scenario.
    LoginAttemptState.objects.all().delete()
    policy = get_security_settings()
    policy.login_failure_limit = attempts - 1
    policy.save()
    deadline = None
    for index in range(1, attempts):
        at_threshold = index == attempts - 1
        expected = "account_locked" if at_threshold else "credential_failure"
        events = (
            ["credential_failure", "account_locked"]
            if at_threshold
            else ["credential_failure"]
        )
        submit(
            f"account_failure_{index}",
            {**wrong, "cf-turnstile-response": issue_token()},
            expected,
            events,
            index,
        )
        if at_threshold:
            deadline = LoginAttemptState.objects.get().blocked_until
    submit(
        "correct_password_during_lock",
        {**wrong, "password": password, "cf-turnstile-response": issue_token()},
        "active_lock",
        [],
        attempts - 1,
    )
    if LoginAttemptState.objects.get().blocked_until != deadline:
        rows[-1]["result"] = "FAIL"
    advance(timedelta(seconds=900))
    submit(
        "exact_end_of_lock",
        {**wrong, "password": password, "cf-turnstile-response": issue_token()},
        "authenticated",
        [],
        0,
    )
    browser.cookies.clear()
    browser.request()
    submit(
        "canary_before_other_gates",
        {**wrong, "login": "e11-bot-trap", "website": "bot"},
        "canary_used",
        ["canary_used"],
        0,
    )
    queued = CanarySignal.objects.filter(status="pending", attempts=0).count()
    rows[-1]["queued_signals"] = queued
    if queued != 1:
        rows[-1]["result"] = "FAIL"
    if ip_protection:
        # Separate spraying fixture, retaining one IP across every HTTP request.
        LoginAttemptState.objects.all().delete()
        IPAttemptState.objects.all().delete()
        policy = get_security_settings()
        policy.login_failure_limit = 10
        policy.ip_failure_limit = 2
        policy.save()
        submit(
            "ip_first_login",
            {**wrong, "login": "spray-a", "cf-turnstile-response": issue_token()},
            "credential_failure",
            ["credential_failure"],
            1,
            expected_ip_count=1,
        )
        submit(
            "ip_success_keeps_counter",
            {**wrong, "password": password, "cf-turnstile-response": issue_token()},
            "authenticated",
            [],
            0,
            expected_ip_count=1,
        )
        browser.cookies.clear()
        browser.request()
        submit(
            "ip_second_login_threshold",
            {**wrong, "login": "spray-b", "cf-turnstile-response": issue_token()},
            "ip_locked",
            ["credential_failure", "ip_locked"],
            1,
            expected_ip_count=2,
        )
        deadline = IPAttemptState.objects.get().blocked_until
        submit(
            "ip_third_login_blocked",
            {**wrong, "login": "spray-c", "cf-turnstile-response": issue_token()},
            "active_ip_lock",
            [],
            0,
            expected_ip_count=2,
        )
        if IPAttemptState.objects.get().blocked_until != deadline:
            rows[-1]["result"] = "FAIL"
        advance(timedelta(seconds=900))
        submit(
            "ip_exact_end_of_lock",
            {**wrong, "password": password, "cf-turnstile-response": issue_token()},
            "authenticated",
            [],
            0,
            expected_ip_count=0,
        )
    return rows


def run_lab(options):
    sys.path.insert(0, str(ROOT))
    from django.conf import settings

    if settings.configured:
        raise RuntimeError("Uruchom laboratorium w osobnym procesie Pythona.")
    # Force an isolated settings module before loading Django. It never reads .env.
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
    import django

    django.setup()
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    from django.db import connections
    from django.utils import timezone

    from apps.security import captcha
    from apps.security.models import CanaryIdentity
    from apps.security.selectors import get_security_settings

    with tempfile.TemporaryDirectory(prefix="e11-bot-") as folder:
        settings.DATABASES["default"]["NAME"] = str(Path(folder) / "lab.sqlite3")
        settings.AUDIT_INTEGRITY_DIR = Path(folder) / "audit-integrity"
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.TURNSTILE_SITE_KEY = "offline-lab-site"
        settings.TURNSTILE_SECRET_KEY = "offline-lab-secret"
        settings.TURNSTILE_ALLOWED_HOSTNAMES = ["127.0.0.1"]
        call_command("migrate", verbosity=0, interactive=False)
        from apps.audit.checkpoints import initialize

        initialize()  # Explicit trust bootstrap for this disposable lab only.
        policy = get_security_settings()
        attempts_limit = options.attempts - 1
        policy.login_failure_limit = max(2, attempts_limit)
        policy.ip_limit_enabled = options.ip_protection
        policy.save()
        password = secrets.token_urlsafe(24)
        get_user_model().objects.create_user(
            "e11-bot-account", password=password, credential_mode="PERMANENT"
        )
        CanaryIdentity.objects.create(login_key="e11-bot-trap")
        current = timezone.now()
        started_at = current.isoformat()
        original_now = timezone.now
        original_verify = captcha._siteverify
        tokens = {}

        def now():
            return current

        def advance(delta):
            nonlocal current
            current += delta

        def issue_token():
            token = secrets.token_urlsafe(24)
            tokens[token] = now().isoformat()
            return token

        def verify(token):
            return {
                "success": token in tokens,
                "action": "login",
                "hostname": "127.0.0.1",
                "challenge_ts": tokens.get(token),
            }

        timezone.now = now
        captcha._siteverify = verify
        server = make_server(
            options.host, 0, get_wsgi_application(), handler_class=QuietHandler
        )
        worker = threading.Thread(
            target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True
        )
        worker.start()
        try:
            browser = LocalBrowser(
                f"http://{options.host}:{server.server_port}", options.interval
            )
            rows = run_scenarios(
                browser,
                options.attempts,
                now,
                advance,
                issue_token,
                password,
                options.ip_protection,
            )
            return {
                "profile": "isolated-loopback-controlled-provider",
                "started_at": started_at,
                "clock": "controlled; advanced at lock boundaries",
                "clock_advance_seconds": 1800 if options.ip_protection else 900,
                "ip_protection": options.ip_protection,
                "ip_spraying_threshold": 2 if options.ip_protection else None,
                "provider": "offline transport fixture; real adapter and HTTP",
                "threshold": attempts_limit,
                "lock_seconds": 900,
                "requests": browser.requests,
                "interval_seconds": options.interval,
                "rows": rows,
                "passed": all(row["result"] == "PASS" for row in rows),
            }
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=5)
            captcha._siteverify = original_verify
            timezone.now = original_now
            connections.close_all()


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--attempts", type=int, choices=range(2, 11), default=3)
    parser.add_argument("--interval", type=float, default=0.25)
    parser.add_argument("--ip-protection", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args(argv)
    if not 0.2 <= options.interval <= 2:
        parser.error("Przerwa między żądaniami musi wynosić 0,2–2 sekundy.")
    return options


def main():
    options = arguments()
    result = run_lab(options)
    options.output.parent.mkdir(parents=True, exist_ok=True)
    options.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "passed": result["passed"],
                "scenarios": len(result["rows"]),
                "requests": result["requests"],
            }
        )
    )
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
