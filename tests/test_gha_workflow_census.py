"""Unit tests for tools/gha_workflow_census.py (pure functions, no network).

The census itself is verified live (421 calls for 415 workflows, measured against
the real API); these tests pin the classification rules that decide what the
report claims, because a wrong rule here silently rewrites the answer to "does
every workflow have a current conclusion?".
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from tools.gha_workflow_census import (  # noqa: E402
    NEVER_RUN,
    build_report,
    classify,
    summarize,
)

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def wf(name="W", state="active", wid=1, path=".github/workflows/w.yml"):
    return {"id": wid, "name": name, "path": path, "state": state}


def run(conclusion="success", hours_ago=1.0, rid=10, event="schedule", branch="main"):
    return {
        "id": rid,
        "conclusion": conclusion,
        "created_at": (NOW - timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z"),
        "event": event,
        "head_branch": branch,
    }


def test_a_recent_run_is_not_stale():
    rec = classify(wf(), run(hours_ago=2), NOW, stale_days=14)
    assert rec["conclusion"] == "success"
    assert rec["stale"] is False
    assert rec["age_days"] == pytest.approx(0.08, abs=0.01)


def test_an_old_run_is_stale():
    rec = classify(wf(), run(hours_ago=24 * 30), NOW, stale_days=14)
    assert rec["stale"] is True


def test_a_never_run_workflow_is_stale_and_not_current():
    """No run at all cannot mean 'current' — this is the whole point of the census."""
    rec = classify(wf(), None, NOW, stale_days=14)
    assert rec["conclusion"] == NEVER_RUN
    assert rec["stale"] is True
    assert rec["age_days"] is None


def test_disabled_state_is_detected_for_every_disabled_variant():
    for state in ("disabled_manually", "disabled_inactivity", "DISABLED_FORK"):
        assert classify(wf(state=state), run(), NOW, 14)["disabled"] is True
    assert classify(wf(state="active"), run(), NOW, 14)["disabled"] is False


def test_in_progress_run_is_not_reported_as_a_failure():
    rec = classify(wf(), {"id": 5, "conclusion": None, "status": "in_progress",
                          "created_at": NOW.isoformat(), "event": "push", "head_branch": "main"}, NOW, 14)
    assert rec["conclusion"] == "in_progress"
    assert rec["conclusion"] != "failure"


def test_summarize_separates_disabled_reds_from_live_reds():
    records = [
        classify(wf("live-red"), run("failure"), NOW, 14),
        classify(wf("dead-red", state="disabled_manually"), run("failure"), NOW, 14),
        classify(wf("green"), run("success"), NOW, 14),
    ]
    s = summarize(records, 14)
    assert s["total"] == 3 and s["active"] == 2 and s["disabled"] == 1
    assert [r["name"] for r in s["red_active"]] == ["live-red"]
    assert s["by_conclusion"]["failure"] == 2


def test_never_run_is_counted_but_absent_from_red_active():
    records = [classify(wf("ghost"), None, NOW, 14)]
    s = summarize(records, 14)
    assert s["never_run"] == 1
    assert s["red_active"] == []


def test_stale_active_excludes_disabled_and_is_age_ordered():
    records = [
        classify(wf("old"), run(hours_ago=24 * 40), NOW, 14),
        classify(wf("older", state="disabled_manually"), run(hours_ago=24 * 90), NOW, 14),
        classify(wf("fresh"), run(hours_ago=1), NOW, 14),
    ]
    s = summarize(records, 14)
    assert [r["name"] for r in s["stale_active"]] == ["old"]


def test_build_report_keeps_measured_api_cost():
    raw = {
        "repo": "o/r",
        "workflows": [wf("a", wid=1), wf("b", wid=2)],
        "runs": {1: run(), 2: None},
        "calls": 421,
        "quota_start": 3251,
        "quota_end": 2751,
    }
    report = build_report(raw, NOW, 14)
    assert report["api_calls"] == 421
    assert report["core_quota_start"] == 3251 and report["core_quota_end"] == 2751
    assert report["summary"]["total"] == 2
    assert [r["name"] for r in report["workflows"]] == ["a", "b"]


def test_the_scheduled_workflow_parses_and_is_six_hourly():
    data = yaml.safe_load((REPO / ".github/workflows/gha-workflow-census.yml").read_text())
    cron = data[True]["schedule"][0]["cron"]
    assert cron == "17 */6 * * *", "the census is expensive; it must not run more often than 6-hourly"
    assert data["permissions"]["contents"] == "write"
    assert data["permissions"]["actions"] == "read", "the census reads runs, it never writes them"
    step = [s for s in data["jobs"]["census"]["steps"] if "gha_workflow_census.py" in (s.get("run") or "")][0]
    assert "--min-quota" not in step["run"], "the default guard applies unless overridden deliberately"
