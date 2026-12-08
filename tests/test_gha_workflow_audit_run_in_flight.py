"""t_158bcd32: an in-flight latest run must never be reported OK.

Before this, an in-flight latest run younger than an hour added no finding and
`findings` fell back to ["OK"], so the 13:46Z census reported 17 of 19 busy rows
clean without a measurement or a log scan. RUN_IN_FLIGHT is its own state: the
query succeeded (so it is not RUN_QUERY_FAILED) and the run has no conclusion (so
it is not a pass).
"""
from __future__ import annotations

import subprocess
from datetime import datetime, timedelta, timezone

from scripts import gha_workflow_audit as audit_mod


class _Completed:
    returncode = 1
    stdout = ""
    stderr = ""


def _definition(**overrides):
    base = {
        "triggers": ["schedule"],
        "cron": ["0 6 * * *"],
        "expected_interval_h": 24.0,
        "found": True,
        "paths_filtered": False,
        "tolerates_failure": False,
        "dead_guards": [],
        "oneoff": False,
    }
    base.update(overrides)
    return base


def _run(status, conclusion, minutes_ago):
    ts = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat(timespec="seconds")
    return {
        "id": 1,
        "status": status,
        "conclusion": conclusion,
        "created_at": ts,
        "head_sha": "deadbeef",
        "event": "schedule",
        "html_url": "https://example.invalid/run/1",
    }


def _audit(monkeypatch, tmp_path, run):
    wf = {
        "id": 42,
        "name": "Stub Workflow",
        "path": ".github/workflows/stub.yml",
        "state": "active",
        "html_url": "https://example.invalid/wf",
    }
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Completed())
    monkeypatch.setattr(audit_mod, "paginate", lambda *a, **k: [wf])
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, {"sha": "deadbeef"}))
    monkeypatch.setattr(audit_mod, "parse_definition", lambda path: _definition())
    monkeypatch.setattr(audit_mod, "fetch_runs", lambda *a, **k: [run])
    monkeypatch.setattr(audit_mod, "fetch_jobs", lambda *a, **k: [])
    monkeypatch.setattr(audit_mod, "fetch_log_zip", lambda *a, **k: None)
    return audit_mod.audit(
        repo="owner/repo",
        token="stub",
        branch="main",
        log_sample=0,
        job_sample=1,
        do_logs=False,
        limit=None,
        out_dir=tmp_path,
    )


def test_fresh_in_flight_run_is_not_ok(monkeypatch, tmp_path):
    """The defect: 3 minutes in flight used to read OK."""
    result = _audit(monkeypatch, tmp_path, _run("in_progress", None, 3))
    row = result["workflows"][0]
    assert "RUN_IN_FLIGHT" in row["findings"]
    assert row["severity"] != "OK", "an in-flight run has no conclusion to call OK"
    assert result["run_in_flight_count"] == 1


def test_in_flight_queued_is_also_flagged(monkeypatch, tmp_path):
    result = _audit(monkeypatch, tmp_path, _run("queued", None, 1))
    assert "RUN_IN_FLIGHT" in result["workflows"][0]["findings"]
    assert result["run_in_flight_count"] == 1


def test_old_in_flight_run_also_reports_running_long(monkeypatch, tmp_path):
    """Age still escalates: two hours in flight is in-flight AND running long."""
    result = _audit(monkeypatch, tmp_path, _run("in_progress", None, 120))
    findings = result["workflows"][0]["findings"]
    assert "RUN_IN_FLIGHT" in findings
    assert "RUNNING_LONG" in findings


def test_completed_success_run_is_still_ok(monkeypatch, tmp_path):
    """No over-firing: a finished green run stays OK and is not counted."""
    result = _audit(monkeypatch, tmp_path, _run("completed", "success", 3))
    row = result["workflows"][0]
    assert "RUN_IN_FLIGHT" not in row["findings"]
    assert row["severity"] == "OK"
    assert result["run_in_flight_count"] == 0
