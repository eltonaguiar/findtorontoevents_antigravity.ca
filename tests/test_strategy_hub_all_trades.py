#!/usr/bin/env python3
"""Tests for tools/strategy_hub.py write_all_trades() (all_trades.json/.csv).

write_all_trades() consolidates every row's evidence.trades[] into one pair of
artifacts the page fetches (docs/strategy_hub/all_trades.json / .csv). Each
trade carries ALL_TRADES_COLS - identity (strategy_id, symbol, side, entry_ts,
exit_ts), the return (net_pct, gross_pct), and the diagnostics the submissions
already hold (cost_bps_rt, exit_reason, hold_days, entry_px, exit_px, lev) -
runs through the same _normalize_trade() canonicalisation the rendered rows use
(so symbols/sides match the page), and the JSON is strict (allow_nan=False
after _json_safe()) so browsers can parse it.

The exact-equality assertions below are the contract: adding or dropping a
column must be a deliberate change here too. febe37941d widened the row from 6
to 13 fields and left this file asserting the old shape, which is what made
main red on 2026-12-07.

Run:
  python3 -m pytest tests/test_strategy_hub_all_trades.py -q
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def _strict_loads(text):
    """Parse JSON the way a browser does: reject bare Infinity/NaN tokens."""
    def _reject(const):
        raise ValueError("bare JSON constant %r" % const)
    return json.loads(text, parse_constant=_reject)


def _no_constant_tokens(text):
    assert "Infinity" not in text
    assert "-Infinity" not in text
    assert "NaN" not in text


def hub_row(rid="S-01", trades=None, status="CANDIDATE"):
    return {
        "id": rid, "agent": "test", "name": rid, "asset_class": "CRYPTO",
        "side": "LONG", "status": status, "rule": "rule",
        "data_source": "d", "required_n": 100, "falsifier": "mean net <= 0 at n>=100",
        "evidence": {"n": len(trades or []), "trades": trades or []},
    }


def test_write_all_trades_normalizes_and_emits_strict_json(tmp_path):
    rows = [
        hub_row("S-01", [
            {"side": "LONG_ETH", "entry_date": "2026-01-01",
             "exit_date": "2026-01-02", "net_pct": 1.2},
            {"symbol": "BTC/USD", "side": "SHORT", "entry_ts": "2026-01-03T12:00:00Z",
             "exit_ts": "2026-01-04T12:00:00Z", "net_pct": -0.5},
        ]),
        hub_row("S-02", [
            {"side": "BUY ES=F", "entry_ts": "2026-02-01T00:00:00Z",
             "exit_ts": "2026-02-02T00:00:00Z", "net_pct": float("inf")},
        ]),
    ]
    recs = H.write_all_trades(rows, hub_dir=str(tmp_path))

    # symbols/sides recovered exactly as the rendered rows would show them
    assert recs[0]["strategy_id"] == "S-01"
    assert recs[0]["symbol"] == "ETH"
    assert recs[0]["side"] == "LONG"
    assert recs[0]["entry_ts"] == "2026-01-01"
    assert recs[0]["exit_ts"] == "2026-01-02"
    assert recs[1]["symbol"] == "BTC/USD"
    assert recs[1]["side"] == "SHORT"
    assert recs[2]["symbol"] == "ES=F"
    assert recs[2]["side"] == "BUY"
    assert recs[2]["net_pct"] is None  # sanitized, not Infinity

    jpath = os.path.join(str(tmp_path), "all_trades.json")
    cpath = os.path.join(str(tmp_path), "all_trades.csv")
    blob = open(jpath).read()
    _no_constant_tokens(blob)
    data = _strict_loads(blob)
    assert len(data) == 3
    assert data[0] == {"strategy_id": "S-01", "symbol": "ETH", "side": "LONG",
                        "entry_ts": "2026-01-01", "exit_ts": "2026-01-02",
                        "net_pct": 1.2, "gross_pct": None, "cost_bps_rt": None,
                        "exit_reason": None, "hold_days": None, "entry_px": None,
                        "exit_px": None, "lev": None}
    assert set(data[0]) == set(H.ALL_TRADES_COLS), "row keys must match the CSV header"

    with open(cpath, newline="") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == H.ALL_TRADES_COLS
        csv_rows = list(reader)
    assert len(csv_rows) == 3
    assert csv_rows[0]["symbol"] == "ETH"
    assert csv_rows[2]["net_pct"] == ""


def test_write_all_trades_carries_the_diagnostic_fields(tmp_path):
    """febe37941d widened the ledger so audits stop reporting 'absent' for fields the
    submissions already carry. Values, not just keys, have to survive the flatten."""
    rows = [hub_row("S-01", [
        {"symbol": "ETH", "side": "LONG", "entry_ts": "2026-01-01T00:00:00Z",
         "exit_ts": "2026-01-02T00:00:00Z", "net_pct": 1.2, "gross_pct": 1.5,
         "cost_bps_rt": 10, "exit_reason": "target", "hold_days": 1.5,
         "entry_px": 100.0, "exit_px": 101.5, "lev": 2.0},
    ])]
    H.write_all_trades(rows, hub_dir=str(tmp_path))
    rec = _strict_loads(open(os.path.join(str(tmp_path), "all_trades.json")).read())[0]
    assert rec["gross_pct"] == 1.5
    assert rec["cost_bps_rt"] == 10
    assert rec["exit_reason"] == "target"
    assert rec["hold_days"] == 1.5
    assert rec["entry_px"] == 100.0
    assert rec["exit_px"] == 101.5
    assert rec["lev"] == 2.0


def test_write_all_trades_empty_rows_emits_empty_strict_json(tmp_path):
    recs = H.write_all_trades([], hub_dir=str(tmp_path))
    assert recs == []
    blob = open(os.path.join(str(tmp_path), "all_trades.json")).read()
    assert _strict_loads(blob) == []
    with open(os.path.join(str(tmp_path), "all_trades.csv"), newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows == []
