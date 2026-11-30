"""The operator laboratory must remain disposable and prove real HTTP effects."""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    return subprocess.run(
        [sys.executable, "scripts/demonstrate_audit.py", *args],
        cwd=ROOT,
        env={**os.environ, "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


@pytest.mark.parametrize("argument", ["--db", "--host", "--case", "--port"])
def test_laboratory_rejects_arbitrary_database_host_case_or_port(argument):
    result = command(argument, "invalid")
    assert result.returncode == 2


def test_laboratory_will_not_serve_an_existing_database(tmp_path):
    directory = tmp_path / "module3-demo-other"
    directory.mkdir()
    (directory / "fixture.json").write_text(
        json.dumps({"kind": "disposable-audit-lab-v1"}), encoding="utf-8"
    )
    database = directory / "demo.sqlite3"
    database.write_bytes(b"untouched external database")
    result = command("--serve", str(directory))
    assert result.returncode == 2
    assert database.read_bytes() == b"untouched external database"
    result = command("--serve", str(tmp_path / "absent"))
    assert result.returncode == 2 and "Traceback" not in result.stderr


def test_complete_disposable_laboratory_preserves_evidence_after_diagnostics():
    result = command()
    assert result.returncode == 0, result.stderr
    directory = Path(json.loads(result.stdout)["workspace"])
    assert directory.resolve().parent == (ROOT / ".runtime").resolve()
    evidence = json.loads((directory / "results.json").read_text(encoding="utf-8"))
    assert evidence["csv"]["rows"] == 3
    assert (
        evidence["csv"]["sha256"]
        == hashlib.sha256((directory / "filtered.csv").read_bytes()).hexdigest()
    )
    assert [(row["count"], row["window_seconds"]) for row in evidence["alerts"]] == [
        (5, 300),
        (3, 600),
    ]
    assert evidence["cases"]["healthy"]["status"] == "intact"
    for name, case in evidence["cases"].items():
        if name != "healthy":
            assert len(case["checks"]) == 2 and "intact" not in case["checks"]
            assert case["trusted_files_unchanged"] and case["ordinary_append_blocked"]
            assert case["journal_http_status"] == 503
    with sqlite3.connect(directory / "healthy" / "demo.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM audit_securityalert").fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM audit_auditevent").fetchone()[0] > 50
    with sqlite3.connect(directory / "day_deleted" / "demo.sqlite3") as db:
        assert (
            db.execute(
                "SELECT count(*) FROM audit_auditevent WHERE date(occurred_at)=?",
                (evidence["archive_day"],),
            ).fetchone()[0]
            == 0
        )
    public = (directory / "results.json").read_text(encoding="utf-8")
    for forbidden in (
        "incorrect lab credential",
        "proposed laboratory",
        "Set-Cookie",
        "csrfmiddlewaretoken",
    ):
        assert forbidden not in public
    assert (directory / ".session.json").exists()
