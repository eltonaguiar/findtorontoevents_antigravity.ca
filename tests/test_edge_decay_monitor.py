"""Tests for tools/edge_decay_monitor.py (issue #2293).

Covers:
- UNTIERED CRITICAL / DECAYING sets meta.alert_any_hf_tier and alert_tiers().
- CLI --fail-on-alert exits 1 for UNTIERED alerts (previously it only checked S/A/B).
- CLI without --fail-on-alert still exits 0 and writes the JSON report.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from alpha_engine.conviction_stack import load_conviction_tiers_config  # noqa: E402
from tools import edge_decay_monitor as edm  # noqa: E402


def _pick(days_ago: float, won: bool, now: datetime) -> dict:
    return {
        "exit_time": (now - timedelta(days=days_ago)).isoformat(),
        "status": "WON" if won else "LOST",
    }


def _picks(now: datetime, *, recent_n: int, recent_wins: int,
           baseline_n: int, baseline_wins: int) -> list[dict]:
    picks = []
    for i in range(recent_n):
        picks.append(_pick(2 + (i % 5), i < recent_wins, now))
    for i in range(baseline_n):
        picks.append(_pick(60 + (i % 10), i < baseline_wins, now))
    return picks


def test_untiered_low_wr_decays_without_absolute_floor():
    # 2026-12-16: the 0.45 absolute floor applies only to HF tiers (S/A/B).
    # UNTIERED at 1/5 recent WR with 6/10 baseline is DECAYING (40pp), not CRITICAL.
    now = datetime(2026, 12, 15, 12, 0, 0)
    rep = edm.rolling_edge_report(
        _picks(now, recent_n=5, recent_wins=1, baseline_n=10, baseline_wins=6),
        cfg=load_conviction_tiers_config(),
        now=now,
    )
    assert rep["tiers"]["UNTIERED"]["status"] == "DECAYING"
    assert rep["meta"]["alert_any_hf_tier"] is True
    assert "UNTIERED:DECAYING" in edm.alert_tiers(rep)


def test_untiered_opt_in_critical_floor_sets_alert_flag_and_alert_tiers():
    now = datetime(2026, 12, 15, 12, 0, 0)
    rep = edm.rolling_edge_report(
        _picks(now, recent_n=5, recent_wins=1, baseline_n=10, baseline_wins=6),
        cfg=load_conviction_tiers_config(),
        critical_recent_wr_untiered=0.45,
        now=now,
    )
    assert rep["tiers"]["UNTIERED"]["status"] == "CRITICAL"
    assert rep["meta"]["alert_any_hf_tier"] is True
    assert "UNTIERED:CRITICAL" in edm.alert_tiers(rep)


def test_untiered_decaying_sets_alert_flag_and_alert_tiers():
    now = datetime(2026, 12, 15, 12, 0, 0)
    # recent WR 3/5 = 0.60 (>= 0.45 critical floor); baseline WR 9/10 = 0.90
    # => decay_pp = 30 > 10 => DECAYING even though recent_wr is healthy.
    rep = edm.rolling_edge_report(
        _picks(now, recent_n=5, recent_wins=3, baseline_n=10, baseline_wins=9),
        cfg=load_conviction_tiers_config(),
        now=now,
    )
    assert rep["tiers"]["UNTIERED"]["status"] == "DECAYING"
    assert rep["meta"]["alert_any_hf_tier"] is True
    assert "UNTIERED:DECAYING" in edm.alert_tiers(rep)


def test_main_fail_on_alert_exits_1_for_untiered(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    closed = tmp_path / "closed_picks.json"
    closed.write_text(
        json.dumps(_picks(now, recent_n=5, recent_wins=1,
                          baseline_n=10, baseline_wins=8)),
        encoding="utf-8",
    )
    out = tmp_path / "edge_decay_report.json"

    monkeypatch.setattr(
        sys, "argv",
        ["edge_decay_monitor.py", "--closed-path", str(closed),
         "--json-out", str(out), "--fail-on-alert"],
    )
    rc = edm.main()
    assert rc == 1
    data = json.loads(out.read_text(encoding="utf-8"))
    # 2026-12-16: UNTIERED low WR without an absolute floor is DECAYING (alert still exits 1).
    assert data["tiers"]["UNTIERED"]["status"] == "DECAYING"


def test_main_without_fail_flag_exits_0_and_writes_report(tmp_path, monkeypatch):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    closed = tmp_path / "closed_picks.json"
    closed.write_text(
        json.dumps(_picks(now, recent_n=5, recent_wins=1,
                          baseline_n=10, baseline_wins=8)),
        encoding="utf-8",
    )
    out = tmp_path / "edge_decay_report.json"
    monkeypatch.setattr(
        sys, "argv",
        ["edge_decay_monitor.py", "--closed-path", str(closed),
         "--json-out", str(out)],
    )
    assert edm.main() == 0
    assert out.exists()
