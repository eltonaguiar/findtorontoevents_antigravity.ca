"""Regressions for the registry census' never-ran tier.

Three states must stay distinct:

  * a successful run query that returned zero runs   -> NEVER_RUN / PR_ONLY_NEVER_RUN
  * a successful run query that returned runs        -> classified from the latest run
  * a run query that did not return (404/empty body) -> RUN_QUERY_FAILED

Collapsing the third into the first is what produced "NEVER_RUN" for
Audit Hourly Update (4,277 runs) in the 2026-12-07 census. The quoted top-level
`'on':` key in quant-auditor-fast-pr.yml is the second half of the same bug.
"""

from __future__ import annotations

import subprocess
import zipfile
from io import BytesIO

import pytest

from scripts import gha_workflow_audit as audit_mod


class _Completed:
    returncode = 1
    stdout = ""
    stderr = ""


def _definition(**overrides):
    base = {
        "triggers": ["push"],
        "cron": [],
        "expected_interval_h": None,
        "found": True,
        "paths_filtered": False,
        "tolerates_failure": False,
        "dead_guards": [],
        "oneoff": False,
    }
    base.update(overrides)
    return base


def _run_audit(monkeypatch, tmp_path, *, workflow_path, definition, runs_result):
    wf = {
        "id": 42,
        "name": "Stub Workflow",
        "path": workflow_path,
        "state": "active",
        "html_url": "https://example.invalid/run/1",
    }
    # No git tree in the test: force the "branch unknown" path so every row is
    # classified on its run query rather than on file presence.
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: _Completed())
    monkeypatch.setattr(audit_mod, "paginate", lambda *a, **k: [wf])

    def fake_api_json(session, path, budget, params=None, retries=3):
        if "/commits/" in path:
            return 200, {"sha": "deadbeef"}
        raise AssertionError(f"unexpected api_json call: {path}")

    monkeypatch.setattr(audit_mod, "api_json", fake_api_json)
    monkeypatch.setattr(audit_mod, "parse_definition", lambda path: definition)
    monkeypatch.setattr(audit_mod, "fetch_runs", lambda *a, **k: runs_result)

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


def test_fetch_runs_returns_none_on_404(monkeypatch):
    """A 404 workflow id is an unverified query, not a measured zero."""
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (404, {"message": "Not Found"}))
    assert audit_mod.fetch_runs(None, "owner/repo", 999999, "main", audit_mod.Budget()) is None


def test_fetch_runs_returns_none_on_empty_body(monkeypatch):
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, None))
    assert audit_mod.fetch_runs(None, "owner/repo", 1, "main", audit_mod.Budget()) is None


def test_fetch_runs_returns_none_when_key_missing(monkeypatch):
    monkeypatch.setattr(audit_mod, "api_json", lambda *a, **k: (200, {"total_count": 0}))
    assert audit_mod.fetch_runs(None, "owner/repo", 1, "main", audit_mod.Budget()) is None


def test_fetch_runs_returns_none_on_transient_error(monkeypatch):
    """A failed HTTP call is an unverified query, not a measured zero."""

    def boom(*a, **k):
        raise RuntimeError("gha-workflow-audit: 502 Bad Gateway")

    monkeypatch.setattr(audit_mod, "api_json", boom)
    assert audit_mod.fetch_runs(None, "owner/repo", 1, "main", audit_mod.Budget()) is None


def test_fetch_runs_reraises_when_budget_exhausted(monkeypatch):
    """Rate-limit exhaustion must stop the census, not mark rows unverified."""

    def boom(*a, **k):
        raise RuntimeError("rate limit floor reached")

    monkeypatch.setattr(audit_mod, "api_json", boom)
    budget = audit_mod.Budget()
    budget.exhausted = True
    with pytest.raises(RuntimeError):
        audit_mod.fetch_runs(None, "owner/repo", 1, "main", budget)


def test_fetch_runs_returns_empty_list_for_measured_zero(monkeypatch):
    monkeypatch.setattr(
        audit_mod, "api_json", lambda *a, **k: (200, {"total_count": 0, "workflow_runs": []})
    )
    assert audit_mod.fetch_runs(None, "owner/repo", 1, "main", audit_mod.Budget()) == []


def test_stubbed_failed_query_is_run_query_failed_not_never_run(monkeypatch, tmp_path):
    """Point one workflow id at a 404: MED RUN_QUERY_FAILED, never NEVER_RUN."""
    result = _run_audit(
        monkeypatch,
        tmp_path,
        workflow_path=".github/workflows/stub.yml",
        definition=_definition(triggers=["schedule"]),
        runs_result=None,
    )
    row = result["workflows"][0]
    assert "RUN_QUERY_FAILED" in row["findings"]
    assert "NEVER_RUN" not in row["findings"]
    assert row["severity"] == "MED"
    assert row["run_query"] == "failed"
    assert result["run_query_failed_count"] == 1
    assert result["never_run_tier"]["run_query_failed"] == 1
    assert result["never_run_tier"]["never_run"] == 0
    assert result["never_run_tier"]["query_state"] == "partial"


def test_measured_zero_still_emits_never_run(monkeypatch, tmp_path):
    """The class is not deleted: a 200 with zero runs is still NEVER_RUN."""
    result = _run_audit(
        monkeypatch,
        tmp_path,
        workflow_path=".github/workflows/stub.yml",
        definition=_definition(triggers=["schedule"]),
        runs_result=[],
    )
    row = result["workflows"][0]
    assert "NEVER_RUN" in row["findings"]
    assert result["never_run_tier"]["never_run"] == 1


def test_measured_zero_pr_only_is_pr_only_never_run(monkeypatch, tmp_path):
    result = _run_audit(
        monkeypatch,
        tmp_path,
        workflow_path=".github/workflows/stub.yml",
        definition=_definition(triggers=["pull_request"]),
        runs_result=[],
    )
    row = result["workflows"][0]
    assert "PR_ONLY_NEVER_RUN" in row["findings"]
    assert result["never_run_tier"]["pr_only_never_run"] == 1


@pytest.mark.parametrize("key", ["on", "'on'", '"on"'])
def test_parse_quoted_on_key(tmp_path, key):
    workflow = tmp_path / "quoted.yml"
    workflow.write_text(
        f"{key}:\n"
        "  pull_request:\n"
        "    paths:\n"
        "      - 'audit_trail/dashboard_generator.py'\n",
        encoding="utf-8",
    )
    info = audit_mod.parse_definition(str(workflow))
    assert info["triggers"] == ["pull_request"]


def test_parse_quoted_on_key_inline(tmp_path):
    workflow = tmp_path / "inline.yml"
    workflow.write_text("'on': [push, 'pull_request']\n", encoding="utf-8")
    assert audit_mod.parse_definition(str(workflow))["triggers"] == ["push", "pull_request"]


def test_parse_quoted_nested_trigger_key(tmp_path):
    workflow = tmp_path / "nested.yml"
    workflow.write_text("on:\n  'workflow_dispatch':\n  schedule:\n    - cron: '0 6 * * *'\n", encoding="utf-8")
    info = audit_mod.parse_definition(str(workflow))
    assert info["triggers"] == ["workflow_dispatch", "schedule"]


def test_log_scan_stays_line_anchored():
    """Do not weaken the HIGH detector while touching this script."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "0_job.txt",
            "2026-12-07T06:37:33.0000000Z ##[error]Process completed with exit code 1.\n"
            "2026-12-07T06:37:33.0000000Z script echoed: error handling is fine\n"
            "2026-12-07T06:37:33.0000000Z ::error file=x.py,line=3::boom\n",
        )
    buf.seek(0)
    with zipfile.ZipFile(buf) as zf:
        hits = audit_mod.scan_logs(zf)
    samples = [line for lines in hits.values() for line in lines]
    assert any("Process completed with exit code 1." in s for s in samples)
    assert any("::error file=x.py" in s for s in samples)
    assert not any("error handling is fine" in s for s in samples)
