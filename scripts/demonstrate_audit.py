"""Disposable module 3 laboratory; never opens the application's local database.

Run without arguments to create fixtures; --serve WORKSPACE --case CASE exposes
one fixture on loopback. Only the preparation command performs controlled SQL
interference, on newly created copies. No HTTP editing route is installed.
"""

import argparse
import csv
import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import sys
import tempfile
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from wsgiref.simple_server import WSGIRequestHandler, make_server

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
CASES = ("healthy", "changed", "deleted", "day_deleted", "missing_file")
KIND = "disposable-audit-lab-v1"


def private_json(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    path.chmod(0o600)


def checked_workspace(value):
    directory = Path(value).resolve()
    try:
        marker = json.loads((directory / "fixture.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise argparse.ArgumentTypeError(
            "Not a disposable module 3 workspace"
        ) from error
    if (
        directory.parent != RUNTIME.resolve()
        or not directory.name.startswith("module3-demo-")
        or marker != {"kind": KIND}
    ):
        raise argparse.ArgumentTypeError("Not a disposable module 3 workspace")
    for case in CASES:
        location = directory / case
        if location.resolve().parent != directory or location.is_symlink():
            raise argparse.ArgumentTypeError(
                "Fixture paths must stay within the laboratory"
            )
    return directory


def configure(directory, case):
    # Imported before django.setup(): test settings never read .env.
    sys.path.insert(0, str(ROOT))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
    import config.settings.test as lab

    lab.SECRET_KEY = (directory / ".django-secret").read_text(encoding="utf-8")
    lab.DATABASES["default"]["NAME"] = str(directory / case / "demo.sqlite3")
    lab.AUDIT_INTEGRITY_DIR = directory / case / "integrity"
    lab.SESSION_COOKIE_NAME = "module3_demo_session"
    lab.CSRF_COOKIE_NAME = "module3_demo_csrf"
    lab.TURNSTILE_SITE_KEY = "offline-laboratory-site"
    lab.TURNSTILE_SECRET_KEY = "offline-laboratory-secret"
    lab.TURNSTILE_ALLOWED_HOSTNAMES = ["testserver", "127.0.0.1"]
    import django

    django.setup()
    return lab


class ExportForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.active = attrs.get("action") == "/management/audit/export/"
        if self.active and tag == "input" and attrs.get("name"):
            self.fields[attrs["name"]] = attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.active = False


def trusted_files(directory):
    return {path.name: path.read_bytes() for path in directory.glob("*.json")}


def interfere(directory, case, ids, day):
    """Only called for a fresh SQLite backup inside the new laboratory."""
    if case == "missing_file":
        (directory / "integrity" / f"{day}.sha256.json").unlink()
        return
    trigger = "audit_no_update" if case == "changed" else "audit_no_delete"
    with sqlite3.connect(directory / "demo.sqlite3") as db:
        definition = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (trigger,)
        ).fetchone()[0]
        # Names come exclusively from the fixed allowlist above, never CLI input.
        db.execute(f"DROP TRIGGER {trigger}")
        if case == "changed":
            db.execute(
                "UPDATE audit_auditevent SET actor_label=? WHERE id=?",
                ("synthetic interference", ids[0]),
            )
        else:
            selected = ids if case == "day_deleted" else ids[:1]
            for event_id in selected:
                db.execute("DELETE FROM audit_auditevent WHERE id=?", (event_id,))
        db.execute(definition)


def prepare():
    RUNTIME.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="module3-demo-", dir=RUNTIME))
    directory.chmod(0o700)
    private_json(directory / "fixture.json", {"kind": KIND})
    secret = directory / ".django-secret"
    secret.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    secret.chmod(0o600)
    for case in CASES:
        (directory / case).mkdir(mode=0o700)
    lab = configure(directory, "healthy")
    from django.core.management import call_command
    from django.db import connections, transaction
    from django.test import Client
    from django.utils import timezone

    from apps.accounts.models import User
    from apps.audit.catalog import Action, Reason, Result
    from apps.audit.checkpoints import initialize, inspect_integrity
    from apps.audit.models import AuditEvent, SecurityAlert
    from apps.audit.recorder import AuditUnavailable, operator_context, record_event
    from apps.security import captcha
    from apps.security.selectors import get_security_settings

    call_command("migrate", verbosity=0, interactive=False)
    initialize()
    # Explicitly synthetic markers provide two UTC days and pagination >50 rows.
    old_time = timezone.now() - timedelta(days=2)
    with patch("django.utils.timezone.now", return_value=old_time):
        archived = [
            record_event(
                operator_context(),
                Action.ADMIN_RECOVERED,
                Result.FAILURE,
                Reason.CONFLICT,
            ).pk
            for _ in range(2)
        ]
    with transaction.atomic():
        for _ in range(55):
            record_event(
                operator_context(),
                Action.ADMIN_RECOVERED,
                Result.FAILURE,
                Reason.CONFLICT,
            )
    policy = get_security_settings()
    policy.idle_timeout_minutes = 60
    policy.save()
    passwords = {name: secrets.token_urlsafe(32) for name in ("ADMIN", "qa-pracownik")}
    for name, role in (("ADMIN", "ADMIN"), ("qa-pracownik", "EMPLOYEE")):
        User.objects.create_user(
            name,
            password=passwords[name],
            role=role,
            credential_mode="PERMANENT",
            password_changed_at=timezone.now(),
        )
    worker_id = User.objects.get(username="qa-pracownik").pk
    User.objects.create_user(
        "qa-cel-logowania",
        password=secrets.token_urlsafe(32),
        role="READER",
        credential_mode="PERMANENT",
        password_changed_at=timezone.now(),
    )
    issued = {}

    def post(client, path, data, action):
        if lab.CSRF_COOKIE_NAME not in client.cookies:
            client.get("/login/")
        token = uuid4().hex
        issued[token] = {
            "success": True,
            "hostname": "testserver",
            "action": action,
            "challenge_ts": timezone.now().isoformat(),
        }
        return client.post(
            path,
            {
                **data,
                "cf-turnstile-response": token,
                "csrfmiddlewaretoken": client.cookies[lab.CSRF_COOKIE_NAME].value,
            },
            REMOTE_ADDR="192.0.2.19",
        )

    with patch.object(captcha, "_siteverify", side_effect=lambda token: issued[token]):
        failed = Client(enforce_csrf_checks=True)
        for _ in range(5):
            assert (
                post(
                    failed,
                    "/login/",
                    {
                        "login": "qa-cel-logowania",
                        "password": "incorrect lab credential",
                    },
                    "login",
                ).status_code
                == 200
            )
        worker = Client(enforce_csrf_checks=True)
        assert (
            post(
                worker,
                "/login/",
                {"login": "qa-pracownik", "password": passwords["qa-pracownik"]},
                "login",
            ).status_code
            == 302
        )
        for _ in range(3):
            assert (
                post(
                    worker,
                    "/password/change/",
                    {
                        "old_secret": "incorrect old lab credential",
                        "new_secret": "proposed laboratory passphrase 987!",
                        "confirmation": "proposed laboratory passphrase 987!",
                    },
                    "password_change",
                ).status_code
                == 200
            )
        client = Client(enforce_csrf_checks=True)
        assert (
            post(
                client,
                "/login/",
                {"login": "ADMIN", "password": passwords["ADMIN"]},
                "login",
            ).status_code
            == 302
        )
    assert SecurityAlert.objects.count() == 2
    filters = {"action": "password_change", "result": "failure", "target": worker_id}
    response = client.get("/management/audit/", filters)
    assert response.status_code == 200
    form = ExportForm()
    form.feed(response.content.decode())
    assert "snapshot" in form.fields
    response = client.post("/management/audit/export/", form.fields)
    assert response.status_code == 200
    (directory / "filtered.csv").write_bytes(response.content)
    rows = list(
        csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";")
    )
    expected = list(
        AuditEvent.objects.filter(action="password_change", result="failure")
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    assert sorted(int(row[0]) for row in rows[1:]) == expected and len(expected) == 3
    csrf = {"csrfmiddlewaretoken": client.cookies[lab.CSRF_COOKIE_NAME].value}
    assert client.post("/management/audit/verify/", csrf).status_code == 200
    assert inspect_integrity().status == "intact"
    private_json(
        directory / ".session.json",
        {
            name: client.cookies[name].OutputString()
            for name in (lab.SESSION_COOKIE_NAME, lab.CSRF_COOKIE_NAME)
        },
    )
    results = {
        "fixture": KIND,
        "provider": "controlled transport; no external CAPTCHA or Canarytokens calls",
        "synthetic_markers": 57,
        "archive_day": old_time.date().isoformat(),
        "archive_ids": archived,
        "filters": filters,
        "csv": {
            "ids": expected,
            "rows": len(rows) - 1,
            "sha256": hashlib.sha256(response.content).hexdigest(),
        },
        "alerts": list(
            SecurityAlert.objects.order_by("pk").values(
                "rule", "count", "window_seconds", "source_event_id", "audit_event_id"
            )
        ),
        "cases": {"healthy": {"status": "intact"}},
    }
    connections["default"].close()
    source = directory / "healthy"
    for case in CASES[1:]:
        target = directory / case
        with sqlite3.connect(source / "demo.sqlite3") as original:
            with sqlite3.connect(target / "demo.sqlite3") as clone:
                original.backup(clone)
        shutil.copytree(source / "integrity", target / "integrity")
        interfere(target, case, archived, old_time.date().isoformat())
        connection = connections["default"]
        connection.close()
        connection.settings_dict["NAME"] = str(target / "demo.sqlite3")
        from django.conf import settings

        settings.AUDIT_INTEGRITY_DIR = target / "integrity"
        before = trusted_files(target / "integrity")
        checks = []
        for _ in range(2):
            assert client.post("/management/audit/verify/", csrf).status_code == 200
            event = AuditEvent.objects.filter(action="integrity_checked").latest("pk")
            checks.append(event.metadata["status"])
            assert event.metadata["status"] != "intact"
        assert trusted_files(target / "integrity") == before
        try:
            record_event(
                operator_context(),
                Action.ADMIN_RECOVERED,
                Result.FAILURE,
                Reason.CONFLICT,
            )
        except AuditUnavailable:
            pass
        else:
            raise AssertionError("Ordinary append accepted a corrupted journal")
        assert client.get("/management/audit/").status_code == 503
        results["cases"][case] = {
            "checks": checks,
            "trusted_files_unchanged": True,
            "ordinary_append_blocked": True,
            "journal_http_status": 503,
        }
    connections["default"].close()
    private_json(directory / "results.json", results)
    print(
        json.dumps(
            {"workspace": str(directory), "results": str(directory / "results.json")}
        )
    )


def serve(directory, case, port):
    configure(directory, case)
    from django.core.wsgi import get_wsgi_application

    cookies = json.loads((directory / ".session.json").read_text(encoding="utf-8"))
    bootstrap = "/qa/" + uuid4().hex + "/"
    used = False
    application = get_wsgi_application()

    def laboratory(environ, start_response):
        nonlocal used
        if environ.get("PATH_INFO") == bootstrap and not used:
            used = True
            start_response(
                "302 Found",
                [
                    ("Location", "/"),
                    ("Content-Length", "0"),
                    ("Cache-Control", "no-store"),
                    *[("Set-Cookie", value) for value in cookies.values()],
                ],
            )
            return [b""]
        if environ.get("PATH_INFO", "").startswith("/static/"):
            path = (ROOT / "static" / environ["PATH_INFO"][8:]).resolve()
            if path.is_relative_to(ROOT / "static") and path.is_file():
                content = path.read_bytes()
                start_response(
                    "200 OK",
                    [
                        (
                            "Content-Type",
                            "text/css"
                            if path.suffix == ".css"
                            else "application/javascript",
                        ),
                        ("Content-Length", str(len(content))),
                    ],
                )
                return [content]
        return application(environ, start_response)

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, *args):
            pass

    with make_server(
        "127.0.0.1", port, laboratory, handler_class=QuietHandler
    ) as server:
        private_json(
            directory / f"connection-{case}.json",
            {
                "url": f"http://127.0.0.1:{server.server_port}{bootstrap}",
                "base_url": f"http://127.0.0.1:{server.server_port}",
                "case": case,
            },
        )
        print(f"Connection file: {directory / f'connection-{case}.json'}", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", type=checked_workspace, metavar="WORKSPACE")
    parser.add_argument("--case", choices=CASES, default="healthy")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535")
    if args.serve:
        serve(args.serve, args.case, args.port)
    else:
        prepare()


if __name__ == "__main__":
    main()
