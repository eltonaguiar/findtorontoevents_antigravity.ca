"""The guardian must not call a workflow 'never_run' because it fell outside the sample.

`load_runs` fetches FAILURE_GUARD_PAGES x 100 runs. This repo makes ~188 runs per 30
minutes, so 600 runs is a ~1.6-hour lookback: any workflow whose last run is older than
that has no entry in `latest_by_workflow` and used to be reported as `never_run`. At
`generated_at 2026-12-11T00:49:29Z` that label covered 208 of 440 workflows, and 7 of 7
sampled non-reusable ones had in fact run (issue #1966).
"""
from __future__ import annotations

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
pytest.importorskip("requests")
spec = importlib.util.spec_from_file_location(
    "guardian", ROOT / "scripts" / "actions_failure_guardian.py"
)
guardian = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guardian)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def _runs(*ages_minutes: float) -> list[dict]:
    return [
        {"workflow_id": 1, "created_at": (NOW - timedelta(minutes=m)).isoformat(),
         "conclusion": "success"}
        for m in ages_minutes
    ]


def test_workflow_absent_from_window_is_not_labelled_never_run():
    workflows = [
        {"id": 1, "name": "in-window", "path": "a.yml", "state": "active"},
        {"id": 2, "name": "outside-sample", "path": "b.yml", "state": "active"},
    ]
    _, stale = guardian.evaluate_workflow_health(
        workflows=workflows, runs=_runs(5, 10, 20), stale_hours=168, now=NOW
    )
    row = next(r for r in stale if r["workflow_name"] == "outside-sample")
    assert row["reason"] == "not_in_window"
    assert row["created_at"] is None
    assert row["window_hours"] == 0.3  # 20 minutes of sample
    assert "never ran" in row["note"]


def test_never_run_wording_is_gone_from_the_reason_field():
    workflows = [{"id": 9, "name": "x", "path": "x.yml", "state": "active"}]
    _, stale = guardian.evaluate_workflow_health(
        workflows=workflows, runs=_runs(1), stale_hours=168, now=NOW
    )
    assert stale and stale[0]["reason"] == "not_in_window"
    assert all(r["reason"] != "never_run" for r in stale)


def test_old_run_inside_the_sample_still_reports_its_age():
    workflows = [{"id": 1, "name": "old", "path": "a.yml", "state": "active"}]
    _, stale = guardian.evaluate_workflow_health(
        workflows=workflows, runs=_runs(240), stale_hours=1, now=NOW
    )
    assert stale[0]["reason"] == "latest_run_older_than_1h"
    assert stale[0]["age_hours"] == 4.0


def test_disabled_workflow_is_not_reported_as_missing():
    workflows = [{"id": 3, "name": "off", "path": "c.yml", "state": "disabled_manually"}]
    disabled, stale = guardian.evaluate_workflow_health(
        workflows=workflows, runs=_runs(1), stale_hours=168, now=NOW
    )
    assert [d["workflow_name"] for d in disabled] == ["off"]
    assert stale == []
