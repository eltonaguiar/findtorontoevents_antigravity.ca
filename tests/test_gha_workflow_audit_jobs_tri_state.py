"""Regressions for the jobs-query third state and the SILENT_ERROR content guard.

Two leftovers from the `fetch_runs` tri-state fix:

  * `fetch_jobs` collapsed a failed query to `[]`, so a failed jobs query read as
    "every job fine" (no SKIPPED_JOBS, no evidence attached) instead of as an
    unverified measurement. It now returns `None` for unverified and `[]` only
    for a measured zero, and the caller records MED `JOBS_QUERY_FAILED`.
  * `MASKED_STEP_FAILURE` was keyed on `step.conclusion in ("failure", ...)`.
    For the class it names - a `run:` block whose last command succeeded while
    an earlier one failed - GitHub reports the step as `success` with
    `outcome: None`, so the detector fired on 0 of 425 workflows while the text
    scan saw 7. It is retired; the text scan is the only detector and it now
    ignores markers that a reporter printed (trailing backtick) or cited
    (`path:line:` prefix), which is what separated the 6 real hits from
    gha-failure-digest's quoted marker.
"""

from __future__ import annotations

import subprocess
import zipfile
from datetime import datetime, timezone
from io import BytesIO

import pytest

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


def _failed_run(run_id=555):
    return {
        "id": run_id,
        "status": "completed",
        "conclusion": "failure",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "head_sha": "deadbeef",
        "event": "schedule",
        "html_url": "https://example.invalid/run/555",
    }


def _run_audit(monkeypatch, tmp_path, *, runs_result, jobs_result, do_logs=False, log_sample=0, log_zip=None):
    wf = {
        "id": 42,
        "name": "Stub Workflow",
        "path": ".github/workflows/stub.yml",
        "state": "active",
        "html_url": "https://example.invalid/run/1",
    }
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Completed())
    monkeypatch.setattr(audit_mod, "paginate", lambda *a, **k: [wf])

    def fake_api_json(session, path, budget, params=None, retries=3):
        if "/commits/" in path:
            return 200, {"sha": "deadbeef"}
        raise AssertionError(f"unexpected api_json call: {path}")

    monkeypatch.setattr(audit_mod, "api_json", fake_api_json)
    monkeypatch.setattr(audit_mod, "parse_definition", lambda path: _definition())
    monkeypatch.setattr(audit_mod, "fetch_runs", lambda *a, **k: runs_result)

    def fake_fetch_jobs(*a, **k):
        return jobs_result

    monkeypatch.setattr(audit_mod, "fetch_jobs", fake_fetch_jobs)
    # No network: a flagged row is log-scanned even with do_logs=False, so the
    # download must be stubbed (None = log unavailable).
    monkeypatch.setattr(audit_mod, "fetch_log_zip", lambda *a, **k: log_zip)

    return audit_mod.audit(
        repo="owner/repo",
        token="stub",
        branch="main",
        log_sample=log_sample,
        job_sample=1,
        do_logs=do_logs,
        limit=None,
        out_dir=tmp_path,
    )


# --------------------------------------------------------------------------- #
# fetch_jobs: three states
# --------------------------------------------------------------------------- #
def test_fetch_jobs_returns_none_on_non_200(monkeypatch):
    """A stubbed non-200 is an unverified query, not a measured zero."""
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (404, {"message": "Not Found"}))
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) is None


def test_fetch_jobs_returns_none_on_empty_or_non_dict_body(monkeypatch):
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, None))
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) is None
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, [{"id": 1}]))
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) is None


def test_fetch_jobs_returns_none_when_key_missing(monkeypatch):
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, {"total_count": 0}))
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) is None


def test_fetch_jobs_returns_none_on_transient_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("gha-workflow-audit: 502 Bad Gateway")

    monkeypatch.setattr(audit_mod, "api_json", boom)
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) is None


def test_fetch_jobs_reraises_when_budget_exhausted(monkeypatch):
    """Rate-limit exhaustion must stop the census, not mark rows unverified."""

    def boom(*a, **k):
        raise RuntimeError("rate limit floor reached")

    monkeypatch.setattr(audit_mod, "api_json", boom)
    budget = audit_mod.Budget()
    budget.exhausted = True
    with pytest.raises(RuntimeError):
        audit_mod.fetch_jobs(None, "owner/repo", 1, budget)


def test_fetch_jobs_returns_empty_list_for_measured_zero(monkeypatch):
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, {"total_count": 0, "jobs": []}))
    assert audit_mod.fetch_jobs(None, "owner/repo", 1, audit_mod.Budget()) == []


# --------------------------------------------------------------------------- #
# caller: unverified jobs query is its own MED finding
# --------------------------------------------------------------------------- #
def test_stubbed_failed_jobs_query_produces_jobs_query_failed(monkeypatch, tmp_path):
    # Green run: the only finding can come from the jobs query itself.
    run = dict(_failed_run())
    run["conclusion"] = "success"
    result = _run_audit(
        monkeypatch, tmp_path, runs_result=[run], jobs_result=None
    )
    row = result["workflows"][0]
    assert "JOBS_QUERY_FAILED" in row["findings"]
    assert row["jobs_query"] == "failed"
    assert row["severity"] == "MED"
    # No coverage-looking field is left behind that reads "0 masked failures".
    assert "masked_steps" not in row
    assert "MASKED_STEP_FAILURE" not in row["findings"]
    # The unverified count is published, not folded into "clean".
    assert result["jobs_query_failed_count"] == 1
    assert result["jobs_query_failed"][0]["workflow"] == "Stub Workflow"
    assert result["jobs_query_failed"][0]["run_id"] == 555


def test_measured_zero_jobs_is_ok_and_not_a_failed_query(monkeypatch, tmp_path):
    result = _run_audit(monkeypatch, tmp_path, runs_result=[_failed_run()], jobs_result=[])
    row = result["workflows"][0]
    assert row["jobs_query"] == "ok"
    assert "JOBS_QUERY_FAILED" not in row["findings"]
    assert row["skipped_jobs"] == []
    assert result["jobs_query_failed_count"] == 0


def test_skipped_jobs_still_detected_from_a_verified_query(monkeypatch, tmp_path):
    jobs = [{"name": "deploy", "conclusion": "skipped", "steps": []}]
    result = _run_audit(
        monkeypatch, tmp_path, runs_result=[_failed_run()], jobs_result=jobs
    )
    row = result["workflows"][0]
    assert row["jobs_query"] == "ok"
    assert row["skipped_jobs"] == ["deploy"]
    assert "SKIPPED_JOBS" in row["findings"]


def test_masked_step_failure_is_retired():
    assert "MASKED_STEP_FAILURE" not in audit_mod.HIGH_SEVERITY
    assert "MASKED_STEP_FAILURE" not in audit_mod.MED_SEVERITY
    assert "JOBS_QUERY_FAILED" in audit_mod.MED_SEVERITY


# --------------------------------------------------------------------------- #
# SILENT_ERROR content guard
# --------------------------------------------------------------------------- #
def _log_zip(*lines: str) -> zipfile.ZipFile:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("0_job.txt", "\n".join(lines) + "\n")
    buf.seek(0)
    return zipfile.ZipFile(buf)


TS = "2026-12-08T01:00:00.0000000Z "


def test_scan_logs_keeps_real_marker():
    with _log_zip(TS + "##[error]Process completed with exit code 1.") as zf:
        hits = audit_mod.scan_logs(zf)
    assert "runner_error_marker" in hits
    assert any("Process completed with exit code 1." in s for s in hits["runner_error_marker"])
    assert audit_mod.IGNORED_MARKER_KEY not in hits


def test_scan_logs_ignores_quoted_marker_with_trailing_backtick():
    """The digest's printed quote: `##[error]Process completed with exit code 1.`"""
    with _log_zip(TS + "##[error]Process completed with exit code 1.`") as zf:
        hits = audit_mod.scan_logs(zf)
    assert "runner_error_marker" not in hits
    assert "nonzero_exit" not in hits
    ignored = hits[audit_mod.IGNORED_MARKER_KEY]
    assert any("exit code 1." in s for s in ignored)


def test_scan_logs_ignores_reporter_file_line_annotation():
    with _log_zip(TS + "reports/gha_raw_logs_latest.md:37:Process completed with exit code 1.") as zf:
        hits = audit_mod.scan_logs(zf)
    assert "nonzero_exit" not in hits
    assert audit_mod.IGNORED_MARKER_KEY in hits


def test_guard_is_narrow_a_backtick_inside_a_real_message_still_counts():
    with _log_zip(TS + "##[error]sh: `npm`: command not found") as zf:
        hits = audit_mod.scan_logs(zf)
    assert "runner_error_marker" in hits


def test_quoted_only_hit_does_not_raise_silent_error(monkeypatch, tmp_path):
    """A green run whose only log hit is a quoted marker is not a false green."""
    run = dict(_failed_run())
    run["conclusion"] = "success"

    zf = _log_zip(TS + "##[error]Process completed with exit code 1.`")

    result = _run_audit(
        monkeypatch, tmp_path, runs_result=[run], jobs_result=[], do_logs=True, log_sample=1,
        log_zip=zf,
    )
    row = result["workflows"][0]
    assert "SILENT_ERROR" not in row["findings"]
    assert row["log_hits"][audit_mod.IGNORED_MARKER_KEY]
    assert result["silent_error_guard"]["ignored_rows"][0]["workflow"] == "Stub Workflow"

def test_markdown_publishes_finding_distribution_so_a_disappearing_class_shows():
    """A class that stops being reported must be visible on the summary itself.

    MASKED_STEP_FAILURE read 0/425 for months while the text scan saw 7. Only a
    per-code count on the rendered summary makes that kind of silent loss a
    number a reader can compare against the previous census.
    """
    rows = [
        {"severity": "OK", "workflow": "A", "state": "active", "findings": ["OK"],
         "run": {}, "age_hours": 1.0, "cadence_hours": 24.0, "path": "a.yml", "id": 1},
        {"severity": "MED", "workflow": "B", "state": "active",
         "findings": ["JOBS_QUERY_FAILED", "SILENT_ERROR"], "run": {}, "age_hours": 1.0,
         "cadence_hours": 24.0, "path": "b.yml", "id": 2},
        {"severity": "LOW", "workflow": "C", "state": "active",
         "findings": ["JOBS_QUERY_FAILED"], "run": {}, "age_hours": 1.0,
         "cadence_hours": 24.0, "path": "c.yml", "id": 3},
    ]
    result = {
        "generated_at": "2026-12-08T00:00:00+00:00", "repo": "owner/repo", "branch": "main",
        "head_sha": "deadbeef", "workflow_count": 3, "severity_counts": {"OK": 1, "MED": 1, "LOW": 1},
        "api_calls": 3, "budget_exhausted": False, "logs_scanned": 0,
        "run_query_failed_count": 0, "jobs_query_failed_count": 2,
        "silent_error_guard": {"ignored_rows": []}, "never_run_tier": {}, "workflows": rows,
    }
    md = audit_mod.render_markdown(result)
    dist_line = next(l for l in md.splitlines() if l.startswith("- finding distribution:"))
    assert "JOBS_QUERY_FAILED=2" in dist_line
    assert "SILENT_ERROR=1" in dist_line
    assert "OK=1" in dist_line
