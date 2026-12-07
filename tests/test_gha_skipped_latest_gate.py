"""Tests for tools/gha_skipped_latest_gate.py.

The gate exists because a run whose every job skipped exits 0 and renders green.
These tests pin the three decisions that make it a gate rather than a report:
which workflows count as scheduled, which run is "latest", and what counts as a
finding.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.gha_skipped_latest_gate import (  # noqa: E402
    findings,
    latest_by_workflow,
    scheduled_paths,
)


def _run(path, conclusion, created="2026-12-07T04:00:00Z", rid=1, event="schedule"):
    return {
        "path": path,
        "conclusion": conclusion,
        "created_at": created,
        "id": rid,
        "event": event,
        "name": path.rsplit("/", 1)[-1],
        "html_url": f"https://example.invalid/runs/{rid}",
    }


# --------------------------------------------------------------------------- #
# scheduled_paths
# --------------------------------------------------------------------------- #
def test_scheduled_paths_detects_top_level_schedule(tmp_path):
    wf = tmp_path / "cron.yml"
    wf.write_text(
        "name: cron\non:\n  schedule:\n    - cron: '5 * * * *'\n"
        "jobs:\n  a:\n    runs-on: ubuntu-latest\n"
    )
    assert scheduled_paths(tmp_path) == {".github/workflows/cron.yml"}


def test_scheduled_paths_ignores_push_only_workflow(tmp_path):
    (tmp_path / "push.yml").write_text(
        "name: p\non:\n  push:\n    branches: [main]\njobs:\n  a:\n    runs-on: ubuntu-latest\n"
    )
    assert scheduled_paths(tmp_path) == set()


def test_scheduled_paths_ignores_schedule_mentioned_in_a_comment(tmp_path):
    """A comment that merely says 'schedule:' must not make a push job look scheduled."""
    (tmp_path / "c.yml").write_text(
        "name: c\n# no schedule: here\non:\n  push: {}\njobs:\n  a:\n    runs-on: ubuntu-latest\n"
    )
    assert scheduled_paths(tmp_path) == set()


# --------------------------------------------------------------------------- #
# latest_by_workflow
# --------------------------------------------------------------------------- #
def test_latest_by_workflow_takes_first_seen_newest_first_listing():
    runs = [
        _run(".github/workflows/a.yml", "skipped", "2026-12-07T04:00:00Z", rid=2),
        _run(".github/workflows/a.yml", "success", "2026-12-07T03:00:00Z", rid=1),
    ]
    latest = latest_by_workflow(runs)
    assert latest[".github/workflows/a.yml"]["id"] == 2


def test_latest_by_workflow_keeps_workflows_separate():
    runs = [
        _run(".github/workflows/a.yml", "success", rid=1),
        _run(".github/workflows/b.yml", "skipped", rid=2),
    ]
    latest = latest_by_workflow(runs)
    assert latest[".github/workflows/a.yml"]["conclusion"] == "success"
    assert latest[".github/workflows/b.yml"]["conclusion"] == "skipped"


# --------------------------------------------------------------------------- #
# findings
# --------------------------------------------------------------------------- #
SCHED = {".github/workflows/a.yml", ".github/workflows/b.yml"}


def test_finding_on_skipped_latest_run():
    latest = {".github/workflows/a.yml": _run(".github/workflows/a.yml", "skipped")}
    out = findings(latest, SCHED, set())
    assert len(out) == 1
    assert out[0]["workflow"] == "a.yml"


def test_success_and_failure_are_not_skipped_findings():
    latest = {
        ".github/workflows/a.yml": _run(".github/workflows/a.yml", "success"),
        ".github/workflows/b.yml": _run(".github/workflows/b.yml", "failure"),
    }
    assert findings(latest, SCHED, set()) == []


def test_non_scheduled_workflow_is_ignored_even_when_skipped():
    latest = {".github/workflows/pr.yml": _run(".github/workflows/pr.yml", "skipped")}
    assert findings(latest, SCHED, set()) == []


def test_workflow_with_no_resolved_run_is_not_a_finding():
    """Unknown is not skipped: an unresolved workflow must not fabricate a pass or a fail."""
    assert findings({}, SCHED, set()) == []


def test_allow_list_suppresses_by_filename_and_by_path():
    latest = {
        ".github/workflows/a.yml": _run(".github/workflows/a.yml", "skipped"),
        ".github/workflows/b.yml": _run(".github/workflows/b.yml", "skipped"),
    }
    # By bare filename.
    assert [f["workflow"] for f in findings(latest, SCHED, {"a.yml"})] == ["b.yml"]
    # By full path.
    assert [f["workflow"] for f in findings(latest, SCHED, {".github/workflows/b.yml"})] == ["a.yml"]
    # Both.
    assert findings(latest, SCHED, {"a.yml", ".github/workflows/b.yml"}) == []


def test_null_conclusion_is_not_a_finding():
    """An in-progress run has conclusion=None; it is not skipped."""
    latest = {".github/workflows/a.yml": _run(".github/workflows/a.yml", None)}
    assert findings(latest, SCHED, set()) == []
