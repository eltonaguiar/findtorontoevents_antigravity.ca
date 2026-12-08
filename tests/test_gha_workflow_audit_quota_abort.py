"""An exhausted quota must abort the census, never publish one.

Why this exists
---------------
`Budget` stops the audit before it exhausts the token (`remaining < floor`), and
`fetch_runs` / `fetch_jobs` re-raise when that happens instead of returning
`None`. That is deliberate: a `None` per workflow would publish one API problem
as ~425 `RUN_QUERY_FAILED` findings, i.e. hundreds of defects that do not exist.

These tests pin the two halves of that contract:

  * the transport-level abort (a 403 with `x-ratelimit-remaining: 0` stops the
    census mid-loop rather than marking every remaining row unverified), and
  * the CLI-level abort (exit code 3 plus an explicit `::error::` message, and
    no `AUDIT workflows=...` line for a job summary to quote as a result).
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from scripts import gha_workflow_audit as audit_mod


class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code = status
        self._body = body if body is not None else {}
        self.headers = headers or {}
        self.text = json.dumps(self._body)[:200]

    def json(self):
        return self._body


class _Session:
    """Runs query returns 200, jobs query returns 403 quota-exhausted."""

    def __init__(self):
        self.calls = []

    def get(self, url, params=None, timeout=None, allow_redirects=False):
        self.calls.append(url)
        if "/commits/" in url:
            return _Resp(200, {"sha": "deadbeef"}, {"x-ratelimit-remaining": "4999"})
        if "/runs" in url:
            # A real exhausted-quota response: 403, no remaining quota, and a
            # retry-after that does not stall the suite.
            return _Resp(
                403,
                {"message": "API rate limit exceeded"},
                {"x-ratelimit-remaining": "0", "retry-after": "0"},
            )
        raise AssertionError(f"unexpected url {url}")


def _definition():
    return {
        "triggers": ["schedule"],
        "cron": ["0 6 * * *"],
        "expected_interval_h": 24.0,
        "found": True,
        "paths_filtered": False,
        "tolerates_failure": False,
        "dead_guards": [],
        "oneoff": False,
    }


def test_exhausted_quota_aborts_the_census_instead_of_marking_rows(monkeypatch, tmp_path):
    workloads = [
        {"id": 1, "name": "Stub A", "path": ".github/workflows/a.yml", "state": "active"},
        {"id": 2, "name": "Stub B", "path": ".github/workflows/b.yml", "state": "active"},
    ]
    session = _Session()

    def fake_run(*a, **k):
        class _C:
            returncode = 1
            stdout = ""
        return _C()

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(audit_mod, "make_session", lambda token: session)
    monkeypatch.setattr(audit_mod, "paginate", lambda *a, **k: workloads)
    monkeypatch.setattr(audit_mod, "parse_definition", lambda path: _definition())

    with pytest.raises(RuntimeError, match="rate limit floor reached"):
        audit_mod.audit(
            repo="owner/repo",
            token="stub",
            branch="main",
            log_sample=0,
            job_sample=1,
            do_logs=False,
            limit=None,
            out_dir=tmp_path,
        )
    # No census was written: an abort must not leave a half-filled artifact for
    # a later step to read as "425 RUN_QUERY_FAILED".
    assert not (tmp_path / "gha_audit.json").exists()
    # ...and the abort happened on the first runs query, not after all of them.
    assert sum(1 for c in session.calls if c.endswith("/runs")) == 1


def test_fetch_runs_reraises_when_budget_exhausted(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("rate limit floor reached")

    monkeypatch.setattr(audit_mod, "api_json", boom)
    budget = audit_mod.Budget()
    budget.exhausted = True
    with pytest.raises(RuntimeError):
        audit_mod.fetch_runs(None, "owner/repo", 1, "main", budget)


def _stub_result():
    return {
        "generated_at": "2026-12-08T00:00:00+00:00",
        "repo": "owner/repo",
        "branch": "main",
        "head_sha": "deadbeef",
        "api_calls": 3,
        "budget_exhausted": False,
        "workflow_count": 2,
        "severity_counts": {"OK": 2},
        "logs_scanned": 0,
        "never_run_tier": {},
        "run_query_failed_count": 0,
        "jobs_query_failed_count": 0,
        "silent_error_guard": {"ignored_rows": []},
        "workflows": [],
    }


def test_main_exits_3_with_an_explicit_message_when_the_audit_aborts(monkeypatch, tmp_path, capsys):
    summary = tmp_path / "summary.md"

    def boom(**kwargs):
        raise RuntimeError("rate limit floor reached")

    monkeypatch.setattr(audit_mod, "audit", boom)
    monkeypatch.setattr(
        sys, "argv",
        ["gha_workflow_audit.py", "--repo", "owner/repo", "--out", str(tmp_path / "out")],
    )
    monkeypatch.setenv("GITHUB_TOKEN", "stub")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert audit_mod.main() == 3
    err = capsys.readouterr().err
    assert "::error::audit aborted before publishing a census" in err
    assert "rate limit floor reached" in err
    assert "NOT a zero-failure census" in err
    assert "aborted" in summary.read_text(encoding="utf-8")
    assert not (tmp_path / "out" / "gha_audit.json").exists()


def test_main_still_publishes_counts_on_a_completed_census(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(audit_mod, "audit", lambda **kwargs: _stub_result())
    monkeypatch.setattr(
        sys, "argv",
        ["gha_workflow_audit.py", "--repo", "owner/repo", "--out", str(tmp_path / "out")],
    )
    monkeypatch.setenv("GITHUB_TOKEN", "stub")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)

    assert audit_mod.main() == 0
    out = capsys.readouterr().out
    assert "AUDIT workflows=2" in out
    assert "RUN_QUERY_FAILED=0" in out
    assert "JOBS_QUERY_FAILED=0" in out

def test_api_json_aborts_on_the_first_exhausted_response_without_sleeping(monkeypatch, capsys):
    """A 403 with no remaining quota must not burn the retry window.

    Previously the first 403 slept the advertised reset (up to 300 s) before the
    next loop iteration noticed the budget was gone - wall-clock spent to learn
    what the response had already said.
    """
    sleeps = []
    monkeypatch.setattr(audit_mod.time, "sleep", lambda s: sleeps.append(s))

    class _Sess:
        calls = 0

        def get(self, url, params=None, timeout=None):
            _Sess.calls += 1
            return _Resp(403, {"message": "API rate limit exceeded"},
                         {"x-ratelimit-remaining": "0"})

    budget = audit_mod.Budget()
    with pytest.raises(RuntimeError, match="rate limit floor reached"):
        audit_mod.api_json(_Sess(), "/repos/owner/repo/actions/workflows", budget)
    assert _Sess.calls == 1
    assert sleeps == []
    assert "no partial census will be published" in capsys.readouterr().err
