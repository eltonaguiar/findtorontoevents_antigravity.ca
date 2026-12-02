#!/usr/bin/env python3
"""The census-to-ledger wiring: does a free census actually get remembered?

The pull ledger only pays for itself if something writes to it without a human
remembering to. These tests pin the two properties that make the wiring safe:

  * a census records what it learned, tagged as free, so a later agent can ask
    instead of re-scraping; and
  * a broken/unwritable ledger degrades to "no record", never to "census failed".

The second matters more. The census reads ~300 runs over HTML pages; losing that
because a JSONL file was on a read-only mount would be a strictly worse outcome
than having no ledger at all.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.gha_pull_ledger import assess, latest_for, load_records  # noqa: E402
from tools.gha_web_census import publish_to_ledger  # noqa: E402


REPORT = {
    "generated_at": "2026-12-02T06:30:00+00:00",
    "repo": "eltonaguiar/findtorontoevents_antigravity.ca",
    "window": {"runs": 300, "oldest": "2026-11-28T00:00:00Z",
               "newest": "2026-12-02T06:00:00Z"},
    "mix": {"success": 250, "failure": 50},
    "unrecovered": [
        {"path": ".github/workflows/backtest-trades-import.yml",
         "name": "Backtest Trades Import", "last_failure": "2026-12-02T05:00:00Z",
         "run_id": 12345, "last_success": "2026-11-30T00:00:00Z",
         "failures": 7, "runs": 15},
    ],
    "health": [
        {"path": ".github/workflows/ci-tests.yml", "name": "CI Tests",
         "runs": 17, "success_rate": 35.3, "failures": 10, "fail_streak": 2,
         "flips": 2, "last": "2026-12-02T06:00:00Z", "last_conclusion": "failure"},
    ],
}


def _records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_census_record_is_written_and_marked_free(tmp_path):
    ledger = tmp_path / "l.jsonl"
    publish_to_ledger(REPORT, REPORT["repo"], ledger=str(ledger))

    recs = _records(ledger)
    assert recs, "a census must record something or the wiring is decorative"

    window = latest_for(recs, "census:2026-12-02T06:00:00Z")
    assert window is not None
    assert window["source"] == "web"
    assert window["cost"] == 0, "HTML census costs no REST quota"
    assert "300 runs" in window["summary"]


def test_health_row_becomes_per_workflow_answer(tmp_path):
    """The point: `check workflow:<path>` should now answer instead of re-scrape."""
    ledger = tmp_path / "l.jsonl"
    publish_to_ledger(REPORT, REPORT["repo"], ledger=str(ledger))

    rec = latest_for(load_records(ledger), "workflow:.github/workflows/ci-tests.yml")
    assert rec is not None
    assert "35.3% ok" in rec["summary"]
    assert assess(rec)["state"] == "fresh"


def test_unrecovered_workflow_is_recorded_even_without_health(tmp_path):
    """--health is optional; a failing workflow must still be remembered."""
    ledger = tmp_path / "l.jsonl"
    report = {k: v for k, v in REPORT.items() if k != "health"}
    publish_to_ledger(report, report["repo"], ledger=str(ledger))

    rec = latest_for(
        load_records(ledger),
        "workflow:.github/workflows/backtest-trades-import.yml")
    assert rec is not None
    assert "no later success" in rec["summary"]
    assert "12345" in rec["summary"]


def test_every_record_fits_the_atomic_append_limit(tmp_path):
    ledger = tmp_path / "l.jsonl"
    publish_to_ledger(REPORT, REPORT["repo"], ledger=str(ledger))
    for line in ledger.read_text().splitlines():
        assert len(line) < 4096, "O_APPEND atomicity is lost above PIPE_BUF"


def test_unwritable_ledger_does_not_raise(tmp_path):
    blocked = tmp_path / "ro"
    blocked.mkdir()
    target = blocked / "l.jsonl"
    target.write_text("")
    os.chmod(blocked, 0o500)  # read+execute, no write
    try:
        publish_to_ledger(REPORT, REPORT["repo"], ledger=str(target))  # must not raise
    finally:
        os.chmod(blocked, 0o700)


def test_ledger_on_a_missing_directory_does_not_raise(tmp_path):
    publish_to_ledger(REPORT, REPORT["repo"],
                      ledger=str(tmp_path / "nope" / "deep" / "l.jsonl"))


def test_empty_report_is_survivable(tmp_path):
    """A census that read nothing yet must not crash the ledger path."""
    ledger = tmp_path / "l.jsonl"
    publish_to_ledger({}, "owner/repo", ledger=str(ledger))
    # No assertion on content - the requirement is simply that it returned.


def test_default_ledger_path_is_the_shared_one():
    """Guards against silently inventing a second, private ledger."""
    import tools.gha_web_census as mod

    src = Path(mod.__file__).read_text()
    assert "reports/gha_pull_ledger.jsonl" in src


def test_no_ledger_flag_exists():
    """--no-ledger must be a real flag, or the escape hatch is imaginary."""
    import tools.gha_web_census as mod

    src = Path(mod.__file__).read_text()
    assert '"--no-ledger"' in src
    assert "if not a.no_ledger:" in src
