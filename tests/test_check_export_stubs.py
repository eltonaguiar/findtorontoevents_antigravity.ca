"""Tests for the analyst-tracker export guard (issue #2163 follow-up).

The guard must fail a stale/zeroed export (the #2118 "green but empty" bug) while
accepting a true zero that this run just wrote — e.g. `total_active: 0` when no
analyst call is open. Freshness, not non-emptiness, is the discriminator.
"""
import base64
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "predictions" / "check_export_stubs.py"


def _load(tmp_path, files):
    spec = importlib.util.spec_from_file_location("check_export_stubs_under_test", MODULE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    data = tmp_path / "data"
    data.mkdir()
    for name, payload in files.items():
        (data / name).write_text(json.dumps(payload))
    module.DATA = data
    return module


def _run(module, argv):
    old = sys.argv
    sys.argv = ["check_export_stubs.py", *argv]
    try:
        return module.main()
    finally:
        sys.argv = old


EMPTY_ACTIVE = {"updated_at": "2026-12-11T15:27:08+00:00", "active_calls": [], "total_active": 0}


def test_strict_mode_still_fails_an_empty_export(tmp_path):
    module = _load(tmp_path, {"analyst_active_calls.json": EMPTY_ACTIVE})
    assert _run(module, []) == 1


def test_empty_export_written_by_this_run_is_accepted(tmp_path):
    module = _load(tmp_path, {"analyst_active_calls.json": EMPTY_ACTIVE})
    # Run started BEFORE the export was written -> the zero is real data.
    assert _run(module, ["--since", "2026-12-11T15:26:00Z"]) == 0


def test_empty_export_not_written_by_this_run_still_fails(tmp_path):
    module = _load(tmp_path, {"analyst_active_calls.json": EMPTY_ACTIVE})
    # Run started AFTER the export was written -> the file is a leftover stub.
    assert _run(module, ["--since", "2026-12-11T15:30:00Z"]) == 1


def test_kol_leaderboard_is_not_required_by_this_workflow(tmp_path):
    """The KOL scraper owns that file (key `total_ranked`); requiring it made the guard unpassable."""
    module = _load(
        tmp_path,
        {
            "analyst_leaderboard.json": {"updated_at": "2026-12-11T15:27:08+00:00", "total_analysts": 51},
            "kol_leaderboard.json": {"updated_at": "2026-04-03T12:07:56+00:00", "total_ranked": 0},
        },
    )
    assert _run(module, []) == 0


def test_populated_export_passes_without_since(tmp_path):
    module = _load(
        tmp_path,
        {
            "analyst_leaderboard.json": {"total_analysts": 51},
            "leaderboard.json": {"total_predictors": 13},
            "active_predictions.json": [{"symbol": "BTCUSDT"}],
        },
    )
    assert _run(module, []) == 0


def test_unparseable_updated_at_is_not_treated_as_fresh(tmp_path):
    module = _load(tmp_path, {"analyst_active_calls.json": {"updated_at": "not-a-date", "total_active": 0}})
    assert _run(module, ["--since", "2026-12-11T15:00:00Z"]) == 1
