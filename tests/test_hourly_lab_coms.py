"""Offline checks for tools/hourly_lab_coms.py (no broker, no network)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import hourly_lab_coms as coms  # noqa: E402


PICK = {
    "pick_id": "2026-12-02T1807Z-technical-AAPL",
    "cycle": "2026-12-02T1807Z",
    "opened_at": "2026-12-02T18:07:00+00:00",
    "asset_class": "EQUITY", "family": "technical", "symbol": "AAPL",
    "side": "LONG", "entry": 350.0, "tp": 354.0, "sl": 342.0, "atr": 4.0,
    "score": 0.42, "cost_bp": 10.0, "max_hold_h": 30.0, "detail": {"trend": 1.0},
}

CLOSED = dict(PICK, closed=True, closed_at="2026-12-04T00:07:00+00:00",
              exit=354.0, exit_reason="TP", gross_pct=1.1429, net_pct=1.0429,
              hours=30.0, hit_tp=True, hit_sl=False)


def test_peer_row_uses_the_peer_schema_and_vocabulary():
    row = coms.peer_row(PICK, "buffy")
    assert row["asset_class"] == "stocks"
    assert row["source_asset_class"] == "EQUITY"
    assert row["direction"] == "long"
    assert row["stop"] == PICK["sl"] and row["target"] == PICK["tp"]
    assert row["notional"] == coms.NOTIONAL == 10_000.0
    assert row["cycle_utc"] == PICK["opened_at"]


def test_class_map_covers_the_lab_universe():
    assert set(coms.CLASS_MAP) == {"EQUITY", "CRYPTO", "FOREX"}
    assert set(coms.CLASS_MAP.values()) == {"stocks", "crypto", "forex"}


def test_compact_cycle_is_topic_safe():
    topic = coms.compact_cycle("2026-12-02T1807Z")
    assert topic == "20261202T1807Z"
    assert ":" not in topic and "-" not in topic


def test_picks_note_contains_a_machine_readable_block():
    note = coms.picks_markdown("2026-12-02T1807Z", [PICK], "buffy", "host")
    assert "~~~json" in note
    block = note.split("~~~json", 1)[1].split("~~~", 1)[0].strip()
    row = json.loads(block)
    assert row["pick_id"] == PICK["pick_id"]
    assert row["asset_class"] == "stocks"


def test_picks_note_only_publishes_the_requested_cycle():
    other = dict(PICK, pick_id="x", cycle="2026-12-02T1907Z")
    note = coms.picks_markdown("2026-12-02T1807Z", [PICK, other], "buffy", "host")
    assert "AAPL" in note
    assert note.count("~~~json") == 1


def test_marks_note_computes_family_stats_and_reports_reason_counts():
    note = coms.marks_markdown([CLOSED], "buffy", "host")
    assert "Per family x class" in note
    row = next(l for l in note.splitlines()
                if l.startswith("| technical | EQUITY |"))
    assert "| 100.0% |" in row and "+104.29" in row
    assert row.rstrip().endswith("| 1 | 0 | 0 |")  # TP=1, SL=0, TIME=0


def test_marks_note_with_no_closes_says_why_instead_of_inventing_results():
    note = coms.marks_markdown([], "buffy", "host")
    assert "cannot close" in note
    assert "Per family x class" not in note


def test_status_counts_reconcile_and_deny_money_readiness():
    st = coms.status_payload([PICK], [CLOSED], "buffy")
    assert st["picks_total"] == 1 and st["resolved_total"] == 1
    assert st["open_total"] == 0
    assert st["money_ready"] is False and st["paper_only"] is True
    assert st["last_cycle"] == PICK["cycle"]


def test_state_roundtrip(tmp_path):
    p = tmp_path / "coms_state.json"
    coms.save_state(p, {"published_pick_cycles": ["2026-12-02T1807Z"]})
    assert coms.load_state(p)["published_pick_cycles"] == ["2026-12-02T1807Z"]


def test_load_state_tolerates_a_missing_or_corrupt_file(tmp_path):
    assert coms.load_state(tmp_path / "missing.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert coms.load_state(bad) == {}


@pytest.mark.parametrize("cycle", ["2026-12-02T1807Z", "2026-12-02T0000Z"])
def test_protocol_note_documents_topic_names_and_differences(cycle):
    note = coms.protocol_markdown("buffy", "host", "wt")
    assert "hourly-lab-picks" in note
    assert "30 h" in note and "1 h" in note
    assert "Paper only" in note
