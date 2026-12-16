"""Offline tests for tools/backfill_penny_outcomes.py (PENNY_STOCK backfill)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import backfill_penny_outcomes as B  # noqa: E402


def _pick(symbol="TEST", entry=1.0, tp=1.3, sl=0.85, date="2026-12-01"):
    return {
        "id": f"penny_{symbol}_2026-12-01",
        "symbol": symbol,
        "entry_price": entry,
        "take_profit": tp,
        "stop_loss": sl,
        "entry_date": date,
        "direction": "LONG",
        "asset_class": "PENNY_STOCK",
    }


def _bar(date, o, h, l, c):
    return {"date": date, "open": o, "high": h, "low": l, "close": c}


def test_tp_hit_fills_at_take_profit():
    bars = [_bar("2026-12-02", 1.02, 1.35, 1.00, 1.30)]
    res = B.resolve_pick(_pick(), fetch_bars=lambda s, d: bars)
    assert res["status"] == "resolved"
    row = res["row"]
    assert row["exit_reason"] == "TP_HIT_REPLAY"
    assert row["status"] == "WON"
    assert abs(row["pnl_pct"] - 0.30) < 1e-6
    assert row["_backfill"] is True


def test_sl_hit_fills_at_stop_loss():
    bars = [_bar("2026-12-02", 0.99, 1.00, 0.80, 0.82)]
    res = B.resolve_pick(_pick(), fetch_bars=lambda s, d: bars)
    assert res["status"] == "resolved"
    row = res["row"]
    assert row["exit_reason"] == "SL_HIT_REPLAY"
    assert row["status"] == "LOST"
    assert abs(row["pnl_pct"] + 0.15) < 1e-6


def test_no_touch_stays_unresolved():
    bars = [_bar("2026-12-02", 1.00, 1.10, 0.90, 1.05)]
    res = B.resolve_pick(_pick(), fetch_bars=lambda s, d: bars)
    assert res["status"] == "no_touch"


def test_no_bars_skipped():
    res = B.resolve_pick(_pick(), fetch_bars=lambda s, d: [])
    assert res["status"] == "no_bars"


def test_gapped_fill_outside_band_is_scale_mismatch():
    # Entry 1.5, bar opens at 13.0: a CYPH-style price-scale mismatch.
    bars = [_bar("2026-12-02", 13.0, 13.5, 12.5, 13.2)]
    res = B.resolve_pick(_pick(entry=1.5, tp=1.95, sl=1.27), fetch_bars=lambda s, d: bars)
    assert res["status"] == "scale_mismatch"
    assert res.get("reason") == "gapped_fill_outside_band"


def test_gapped_fill_inside_band_is_kept():
    # Entry 2.0, gap open 2.40 is a normal gap through a 2.30 TP (+20%).
    bars = [_bar("2026-12-02", 2.40, 2.45, 2.35, 2.42)]
    res = B.resolve_pick(_pick(entry=2.0, tp=2.30, sl=1.70), fetch_bars=lambda s, d: bars)
    assert res["status"] == "resolved"
    row = res["row"]
    assert row["_gapped"] is True
    assert abs(row["pnl_pct"] - 0.20) < 1e-6


def test_ratio_scale_mismatch():
    # Entry 1.0, TP 35.0, bar high 36.0: TP is touched at a 35x exit price.
    bars = [_bar("2026-12-02", 30.0, 36.0, 29.0, 35.5)]
    res = B.resolve_pick(_pick(entry=1.0, tp=35.0, sl=0.5), fetch_bars=lambda s, d: bars)
    assert res["status"] == "scale_mismatch"
    assert "ratio" in res
