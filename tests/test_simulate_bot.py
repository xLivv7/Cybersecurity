"""Exercise the CLI in a fresh process, including the supported input boundaries."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.simulate_bot import LocalBrowser, StopRedirects, run_lab

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["HTTP_PROXY"] = "http://127.0.0.1:1"
    env["NO_PROXY"] = ""
    return subprocess.run(
        [sys.executable, "scripts/simulate_bot.py", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


@pytest.mark.parametrize(
    "extra",
    [
        ["--host", "example.com"],
        ["--host", "0.0.0.0"],
        ["--attempts", "1"],
        ["--attempts", "11"],
        ["--interval", "0"],
        ["--interval", "nan"],
        ["--interval", "3"],
    ],
)
def test_rejects_external_host_or_unbounded_run(extra, tmp_path):
    report = tmp_path / "result.json"
    result = command("--output", str(report), *extra)
    assert result.returncode == 2
    assert not report.exists()


@pytest.mark.parametrize("attempts", [2, 10])
def test_isolated_http_scenarios_at_supported_boundaries(attempts, tmp_path):
    report = tmp_path / "result.json"
    result = command(
        "--output", str(report), "--attempts", str(attempts), "--interval", "0.2"
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["passed"] is True
    assert data["requests"] <= 40
    assert data["threshold"] == attempts - 1
    assert {row["result"] for row in data["rows"]} == {"PASS"}
    scenarios = {row["scenario"]: row for row in data["rows"]}
    assert scenarios["missing_token"]["failure_count"] == 0
    assert scenarios["replay_second_use"]["failure_count"] == 1
    assert scenarios["correct_password_during_lock"]["actual_layer"] == "active_lock"
    assert scenarios["exact_end_of_lock"]["http_status"] == 302
    assert scenarios["canary_before_other_gates"]["events"] == ["canary_used"]
    assert "synthetic-wrong-password" not in report.read_text(encoding="utf-8")


def test_transport_rejects_external_destination_and_stops_redirects():
    with pytest.raises(ValueError):
        LocalBrowser("https://example.com", 0.25)
    assert (
        StopRedirects().redirect_request(None, None, 302, "", {}, "https://example.com")
        is None
    )


def test_request_budget_cannot_be_exceeded():
    browser = LocalBrowser("http://127.0.0.1:12345", 0.25)
    browser.requests = 40
    with pytest.raises(RuntimeError, match="40"):
        browser.request()


def test_lab_refuses_a_process_with_existing_django_configuration():
    with pytest.raises(RuntimeError, match="osobnym procesie"):
        run_lab(None)


def test_spraying_uses_shared_ip_after_successful_login(tmp_path):
    report = tmp_path / "ip-results.json"
    result = command("--output", str(report), "--ip-protection", "--interval", "0.2")
    assert result.returncode == 0, result.stderr
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["passed"] and data["ip_protection"]
    scenarios = {row["scenario"]: row for row in data["rows"]}
    assert scenarios["ip_success_keeps_counter"]["ip_failure_count"] == 1
    assert scenarios["ip_second_login_threshold"]["actual_layer"] == "ip_locked"
    assert scenarios["ip_third_login_blocked"]["failure_count"] == 0
    assert scenarios["ip_exact_end_of_lock"]["ip_failure_count"] == 0
