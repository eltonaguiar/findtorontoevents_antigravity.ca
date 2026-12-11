"""Tests for the digest's live-failure filter (issue #1389, round 3).

The GHA Failure Digest used to publish EVERY latest-run red. In this repo most of
those are not live failures: they are `push` runs on abandoned feature branches,
or workflows somebody disabled. That made a one-hourly reporter read like a
catastrophe while the real red count was one.

These tests pin the policy, including what is deliberately NOT excluded
(`workflow_dispatch` one-offs), and pin the degradation path when the workflow
state lookup fails — the digest must say so rather than pretend it filtered.

No gh binary, no network: `sh`, the state map and summarise_run are all stubbed.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def gha(mod=None):
    spec = importlib.util.spec_from_file_location(
        "gha_raw_logs_filter_under_test", REPO / "tools" / "gha_raw_logs.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(workflow: str, rid: int, *, conclusion: str = "failure",
         event: str = "schedule", branch: str = "main") -> dict:
    return {
        "databaseId": rid,
        "workflowDatabaseId": 900 + rid,
        "name": workflow,
        "workflowName": workflow,
        "conclusion": conclusion,
        "createdAt": "2026-12-04T03:47:00Z",
        "event": event,
        "headBranch": branch,
        "headSha": "abcdef1234",
    }


def _wire(monkeypatch, mod, runs, states, default_branch="main"):
    """Stub every outbound call; return the list of workflows whose logs were fetched."""
    fetched: list[str] = []

    def fake_sh(cmd, binary=False, _rate_retries=0):
        assert cmd[:3] == ["gh", "run", "list"], cmd
        assert "workflowDatabaseId" in " ".join(cmd), "workflow id is needed to map state"
        return json.dumps(runs)

    def fake_summarise(repo, run, save, workers):
        fetched.append(run["workflow"])
        return {**run, "failed_jobs": []}

    monkeypatch.setattr(mod, "sh", fake_sh)
    monkeypatch.setattr(mod, "workflow_state_map", lambda repo: states)
    monkeypatch.setattr(mod, "repo_default_branch", lambda repo: default_branch)
    monkeypatch.setattr(mod, "summarise_run", fake_summarise)
    return fetched


def _report(mod, monkeypatch, runs, states, **kwargs):
    fetched = _wire(monkeypatch, mod, runs, states)
    report = mod.latest_failing("o/r", 300, False, 1, True, **kwargs)
    return report, fetched


def test_disabled_workflow_is_excluded_and_its_logs_are_not_fetched(gha, monkeypatch):
    runs = [_run("Frozen Thing", 1, conclusion="failure")]
    report, fetched = _report(gha, monkeypatch, runs,
                              {"Frozen Thing": "disabled_manually"},
                              exclude_disabled=True)
    assert report["latest_failing"] == []
    assert [e["workflow"] for e in report["excluded"]] == ["Frozen Thing"]
    assert report["excluded"][0]["excluded_reason"] == "disabled_workflow"
    assert fetched == [], "an excluded entry must not cost a log fetch"


def test_push_on_a_feature_branch_is_excluded(gha, monkeypatch):
    """The census's dominant false positive: a one-off push on an abandoned branch."""
    runs = [_run("CI Tests", 2, event="push", branch="fix/gha-commit-contention")]
    report, _ = _report(gha, monkeypatch, runs, {}, exclude_branch_runs=True)
    assert report["latest_failing"] == []
    assert report["excluded"][0]["excluded_reason"] == "push_on_non_default_branch"
    assert report["filters"]["default_branch"] == "main"


def test_push_on_the_default_branch_is_still_a_live_failure(gha, monkeypatch):
    runs = [_run("Commit Pipeline", 3, event="push", branch="main")]
    report, fetched = _report(gha, monkeypatch, runs, {}, exclude_branch_runs=True)
    assert [r["workflow"] for r in report["latest_failing"]] == ["Commit Pipeline"]
    assert report["excluded"] == []
    assert fetched == ["Commit Pipeline"]


def test_schedule_on_the_default_branch_is_never_excluded(gha, monkeypatch):
    runs = [_run("Index All Creator Content", 4, event="schedule", branch="main")]
    report, _ = _report(gha, monkeypatch, runs, {"Index All Creator Content": "active"},
                        exclude_disabled=True, exclude_branch_runs=True)
    assert len(report["latest_failing"]) == 1


def test_workflow_dispatch_one_off_is_kept_on_purpose(gha, monkeypatch):
    """Somebody asked for that run and may still be waiting on it — not excluded."""
    runs = [_run("Ops - laptop sshd", 5, event="workflow_dispatch", branch="main")]
    report, fetched = _report(gha, monkeypatch, runs, {}, exclude_branch_runs=True)
    assert [r["workflow"] for r in report["latest_failing"]] == ["Ops - laptop sshd"]
    assert fetched == ["Ops - laptop sshd"]


def test_flags_off_keeps_the_old_behaviour(gha, monkeypatch):
    runs = [_run("Frozen Thing", 6), _run("CI Tests", 7, event="push", branch="feat/x")]
    report, fetched = _report(gha, monkeypatch, runs, {"Frozen Thing": "disabled_manually"})
    assert len(report["latest_failing"]) == 2
    assert report["excluded"] == []
    assert sorted(fetched) == ["CI Tests", "Frozen Thing"]
    assert report["filters"]["exclude_disabled"] is False


def test_state_lookup_failure_is_reported_not_hidden(gha, monkeypatch):
    """A rate-limited state lookup must not silently look like a clean filter."""
    runs = [_run("Frozen Thing", 8)]
    report, _ = _report(gha, monkeypatch, runs, {}, exclude_disabled=True)
    assert report["filters"]["workflow_states_known"] is False
    assert len(report["latest_failing"]) == 1, "nothing may be excluded on a failed lookup"
    md = gha.render_md(report)
    assert "workflow-state lookup FAILED" in md


def test_render_md_marks_the_excluded_block_and_names_the_reason(gha, monkeypatch):
    runs = [_run("Frozen Thing", 9), _run("CI Tests", 10, event="push", branch="feat/x")]
    report, _ = _report(gha, monkeypatch, runs, {"Frozen Thing": "disabled_manually"},
                        exclude_disabled=True, exclude_branch_runs=True)
    md = gha.render_md(report)
    assert gha.EXCLUDED_START in md and gha.EXCLUDED_END in md
    assert "Frozen Thing" in md and "CI Tests" in md
    assert "`disabled_workflow`" in md and "`push_on_non_default_branch`" in md


def test_issue_body_strips_the_excluded_block(gha, monkeypatch):
    """Reproduce the workflow's awk strip: the ISSUE lists live failures only."""
    runs = [_run("Live Red", 11), _run("Frozen Thing", 12)]
    report, _ = _report(gha, monkeypatch, runs, {"Frozen Thing": "disabled_manually"},
                        exclude_disabled=True)
    md = gha.render_md(report)
    lines, skip = [], False
    for ln in md.splitlines():
        if gha.EXCLUDED_START in ln:
            skip = True
        if not skip:
            lines.append(ln)
        if gha.EXCLUDED_END in ln:
            skip = False
    body = "\n".join(lines)
    assert "## Live Red" in body
    assert "Frozen Thing" not in body
    assert "Excluded:" not in body


# --- skipped latest runs (2026-12-07) -------------------------------------
#
# A run whose conclusion is `skipped` exits 0. Every failure-based view calls that
# healthy, so the AsterDEX cron fired for ~10h on 2026-12-06 with a job guard that
# could never be true and no digest anywhere reported it. These tests pin the new
# behaviour: skipped runs are LISTED, are never counted as failures, and are never
# fetched (a skipped run has no failing job to read).


def test_skipped_run_is_not_a_failure_and_is_not_fetched(gha, monkeypatch):
    runs = [_run("AsterDEX Paper Trading", 20, conclusion="skipped")]
    report, fetched = _report(gha, monkeypatch, runs, {}, include_skipped=True)
    assert report["latest_failing"] == []
    assert [s["workflow"] for s in report["latest_skipped"]] == ["AsterDEX Paper Trading"]
    assert fetched == [], "a skipped run must not cost a log fetch"
    assert report["filters"]["include_skipped"] is True


def test_skipped_support_is_off_by_default(gha, monkeypatch):
    runs = [_run("AsterDEX Paper Trading", 21, conclusion="skipped")]
    report, _ = _report(gha, monkeypatch, runs, {})
    assert report["latest_skipped"] == []
    assert report["latest_failing"] == []


def test_skipped_render_says_it_is_not_a_failure(gha, monkeypatch):
    runs = [_run("AsterDEX Paper Trading", 22, conclusion="skipped")]
    report, _ = _report(gha, monkeypatch, runs, {}, include_skipped=True)
    md = gha.render_md(report)
    assert "ran and did no work" in md
    assert "**not failures**" in md
    assert "AsterDEX Paper Trading" in md
    assert "## AsterDEX Paper Trading" not in md, "a skipped run must not be rendered as a failure entry"
    assert "No live failures among the latest runs scanned." in md


def test_skipped_push_on_a_feature_branch_is_still_excluded(gha, monkeypatch):
    runs = [_run("CI Tests", 23, conclusion="skipped", event="push", branch="feat/x")]
    report, _ = _report(gha, monkeypatch, runs, {}, exclude_branch_runs=True,
                        include_skipped=True)
    assert report["latest_skipped"] == []
    assert report["excluded"] == []


def test_exclusion_reason_prefers_disabled_over_branch(gha):
    entry = {"workflow": "W", "event": "push", "branch": "feat/x"}
    assert gha.exclusion_reason(entry, {"W": "disabled_manually"}, "main", True, True) == "disabled_workflow"
    assert gha.exclusion_reason(entry, {"W": "active"}, "main", True, True) == "push_on_non_default_branch"
    assert gha.exclusion_reason(entry, {"W": "active"}, "main", False, False) is None
    # A push run on a detached/unknown branch (headBranch null) is not excluded:
    # we cannot prove it is off-main, so it stays visible.
    assert gha.exclusion_reason({"workflow": "W", "event": "push", "branch": None},
                                {}, "main", True, True) is None


def test_newer_success_during_log_collection_is_annotated(gha, monkeypatch):
    old = _run("CI Tests", 30)
    newer = {**old, "databaseId": 31, "conclusion": "success",
             "createdAt": "2026-12-04T04:00:00Z"}
    _wire(monkeypatch, gha, [old], {})
    snapshots = iter([[old], [newer, old]])
    monkeypatch.setattr(gha, "sh", lambda *args, **kwargs: json.dumps(next(snapshots)))
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert report["latest_failing"][0]["recovered_by"]["id"] == 31
    assert "newer run `31` succeeded" in gha.render_md(report)


@pytest.mark.parametrize("newer", [
    {"conclusion": "failure"},
    {"conclusion": None},
    {"conclusion": "success", "headBranch": "feature"},
    {"conclusion": "success", "workflowDatabaseId": 9999},
])
def test_unconfirmed_recovery_is_not_annotated(gha, monkeypatch, newer):
    old = _run("CI Tests", 30)
    other = {**old, "databaseId": 31, "createdAt": "2026-12-04T04:00:00Z", **newer}
    _wire(monkeypatch, gha, [old], {})
    snapshots = iter([[old], [other, old]])
    monkeypatch.setattr(gha, "sh", lambda *args, **kwargs: json.dumps(next(snapshots)))
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert "recovered_by" not in report["latest_failing"][0]


def test_failed_recheck_does_not_hide_original_failure(gha, monkeypatch):
    old = _run("CI Tests", 30)
    _wire(monkeypatch, gha, [old], {})
    calls = iter([json.dumps([old]), RuntimeError("API unavailable")])

    def sh(*args, **kwargs):
        result = next(calls)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(gha, "sh", sh)
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert report["latest_failing"][0]["id"] == 30
    assert "recheck failed" in gha.render_md(report)


def test_newer_failure_after_success_is_not_recovered(gha, monkeypatch):
    old = _run("CI Tests", 30)
    success = {**old, "databaseId": 31, "conclusion": "success",
               "createdAt": "2026-12-04T04:00:00Z"}
    failure = {**old, "databaseId": 32, "createdAt": "2026-12-04T04:01:00Z"}
    _wire(monkeypatch, gha, [old], {})
    snapshots = iter([[old], [failure, success, old]])
    monkeypatch.setattr(gha, "sh", lambda *args, **kwargs: json.dumps(next(snapshots)))
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert "recovered_by" not in report["latest_failing"][0]


@pytest.mark.parametrize("conclusion", ["neutral", "startup_failure"])
def test_newer_terminal_result_prevents_stale_recovery(gha, monkeypatch, conclusion):
    old = _run("CI Tests", 30)
    success = {**old, "databaseId": 31, "conclusion": "success",
               "createdAt": "2026-12-04T04:00:00Z"}
    terminal = {**old, "databaseId": 32, "conclusion": conclusion,
                "createdAt": "2026-12-04T04:01:00Z"}
    _wire(monkeypatch, gha, [old], {})
    snapshots = iter([[old], [terminal, success, old]])
    monkeypatch.setattr(gha, "sh", lambda *args, **kwargs: json.dumps(next(snapshots)))
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert "recovered_by" not in report["latest_failing"][0]


def test_successful_rerun_of_same_run_is_annotated(gha, monkeypatch):
    old = _run("CI Tests", 30)
    _wire(monkeypatch, gha, [old], {})
    snapshots = iter([[old], [{**old, "conclusion": "success"}]])
    monkeypatch.setattr(gha, "sh", lambda *args, **kwargs: json.dumps(next(snapshots)))
    report = gha.latest_failing("o/r", 300, False, 1, True)
    assert report["latest_failing"][0]["recovered_by"]["id"] == 30
    assert "rerun `30` succeeded" in gha.render_md(report)


def test_startup_failure_is_reported(gha, monkeypatch):
    report, fetched = _report(gha, monkeypatch, [_run("CI Tests", 30, conclusion="startup_failure")], {})
    assert report["latest_failing"][0]["conclusion"] == "startup_failure"
    assert fetched == ["CI Tests"]
