"""The verdict must describe a non-canonical-status red in its own terms.

status_standardization has no timestamp, so the old message printed
"minutes_stale=None (last=None)" for it, which reads like a missing measurement
rather than "trading_picks holds rows with non-canonical statuses" (run 48168663358).
"""
import io
import json
import os
import sys
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import db_freshness_verdict as dfv  # noqa: E402


def _run(tmp_path, payload):
    p = tmp_path / "db_freshness.json"
    p.write_text(json.dumps(payload), encoding="utf-8")
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        rc = dfv.main(["db_freshness_verdict.py", str(p), "--strict"])
    finally:
        sys.stdout = old
    return rc, out.getvalue()


def test_non_canonical_status_red_names_the_rows_not_a_missing_timestamp(tmp_path):
    rc, out = _run(tmp_path, {"overall": "RED", "checks": [{
        "check": "status_standardization",
        "table": "trading_picks",
        "status": "RED",
        "non_canonical": {"WIN": 3, "closed": 1},
        "n_non_canonical": 4,
    }]})
    assert rc == 1
    assert "non-canonical status row" in out
    assert "WIN=3" in out
    assert "minutes_stale=None" not in out
    assert "standardize_statuses.py" in out


def test_staleness_red_still_reports_the_staleness_figure(tmp_path):
    rc, out = _run(tmp_path, {"overall": "RED", "checks": [{
        "check": "live_picks",
        "table": "trading_picks",
        "status": "RED",
        "minutes_stale": 420,
        "last_pick_at": "2026-12-08 14:00:00",
    }]})
    assert rc == 1
    assert "minutes_stale=420" in out
    assert "2026-12-08 14:00:00" in out


def test_environment_red_does_not_fail_the_job(tmp_path):
    rc, out = _run(tmp_path, {"overall": "RED", "checks": [{
        "check": "live_picks", "table": "trading_picks", "status": "RED",
        "error": "Access denied for user",
    }]})
    assert rc == 0
    assert "ignored" in out
