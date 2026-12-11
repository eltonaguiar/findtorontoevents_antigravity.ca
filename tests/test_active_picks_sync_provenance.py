"""Regression: the closed-picks writer must carry provenance through.

Found 2026-12-10: `pick_data_quality_gate` reported 89.62% of closed rows missing provenance
against a 30% cap, so it could not be enforced. The OPEN rows carry `source_system` (31/31),
`fetch_active_picks` SELECTs it, and then `compute_verdict` -> `append_to_closed_picks_json`
dropped it at two consecutive handoffs. Same defect class as the trust_score/elite_score/
confidence loss this file already documents.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alpha_engine import active_picks_sync as aps


def _pick(**over):
    p = {
        "id": "probe-1",
        "source_system": "multi_asset_cot",
        "symbol": "AAPL",
        "asset_class": "EQUITY",
        "direction": "LONG",
        "entry_price": 100.0,
        "take_profit": 110.0,
        "stop_loss": 90.0,
        "strategy": "probe",
        "status": "OPEN",
    }
    p.update(over)
    return p


def _verdict(**over):
    v = aps.compute_verdict(_pick(**over), 111.0, max_hold_hours=168, win_threshold=0.0005)
    assert v is not None, "a TP breach must produce a transition"
    return v


def _point_writer_at(tmp_path, monkeypatch):
    monkeypatch.setattr(aps, "ROOT", tmp_path)
    (tmp_path / "alpha_engine" / "data").mkdir(parents=True, exist_ok=True)
    return tmp_path / "alpha_engine" / "data" / "closed_picks.json"


def test_verdict_carries_source_system():
    assert _verdict()["source_system"] == "multi_asset_cot", "verdict dropped provenance"


def test_written_row_carries_source_system(tmp_path, monkeypatch):
    ledger = _point_writer_at(tmp_path, monkeypatch)
    aps.append_to_closed_picks_json([_verdict()])
    rows = json.loads(ledger.read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert rows[0]["source_system"] == "multi_asset_cot", f"closed row dropped provenance: {rows[0]}"


def test_missing_provenance_stays_missing(tmp_path, monkeypatch):
    """A row with no source must stay countably provenance-less - never invent a value."""
    ledger = _point_writer_at(tmp_path, monkeypatch)
    v = _verdict(source_system=None)
    assert v["source_system"] is None
    aps.append_to_closed_picks_json([v])
    row = json.loads(ledger.read_text(encoding="utf-8"))[0]
    assert not (row.get("source_system") or row.get("source_id") or row.get("source")), row
