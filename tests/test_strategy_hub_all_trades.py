#!/usr/bin/env python3
"""Tests for tools/strategy_hub.py write_all_trades() (all_trades.json/.csv).

write_all_trades() consolidates every row's evidence.trades[] into one pair of
artifacts the page fetches (docs/strategy_hub/all_trades.json / .csv). Each
trade carries ALL_TRADES_COLS - identity (strategy_id, symbol, side, entry_ts,
exit_ts), the return (net_pct, gross_pct), the diagnostics the submissions
already hold (cost_bps_rt, exit_reason, hold_days, entry_px, exit_px, lev), and
the canonical tier (BACKTEST / PAPER_FORWARD / LIVE_PAPER) that makes a bar
replay separable from a forward paper trade -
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
<<<<<<< HEAD
<<<<<<< HEAD
                        "exit_px": None, "lev": None, "tier": "BACKTEST",
                        # appended 2026-12-08: a pair fill publishes both legs instead of
                        # one symbol (empty for a fill that names one instrument)
                        "symbol_legs": None, "legs_source": None}
=======
                        "exit_px": None, "lev": None, "tier": "BACKTEST"}
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
                        "exit_px": None, "lev": None, "tier": "BACKTEST",
                        # appended 2026-12-08: a pair fill publishes both legs instead of
                        # one symbol (empty for a fill that names one instrument)
                        "symbol_legs": None, "legs_source": None,
                        # appended 2026-12-08: per-leg prices for a pair fill
                        "legs_px": None}
>>>>>>> origin/main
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


def test_write_all_trades_tier_is_never_blank_and_keeps_forward(tmp_path):
    """The flat ledger must separate simulated from live trades on every row.

    Canonical tiers survive; 'bt'/'bar replay' collapse to BACKTEST; a missing
    tier and an exit label ('pivot','loss') are weakest-tier BACKTEST - a trade
    the submission did not tier must not read as forward.
    """
    rows = [
        hub_row("S-01", [
            {"symbol": "BTC", "side": "LONG", "entry_ts": "2026-01-01",
             "exit_ts": "2026-01-02", "net_pct": 1.0, "tier": "BACKTEST"},
            {"symbol": "BTC", "side": "LONG", "entry_ts": "2026-02-01",
             "exit_ts": "2026-02-02", "net_pct": 2.0, "tier": "paper_forward"},
            {"symbol": "BTC", "side": "SHORT", "entry_ts": "2026-03-01",
             "exit_ts": "2026-03-02", "net_pct": -1.0, "tier": "LIVE_PAPER"},
        ]),
        hub_row("S-02", [
            {"symbol": "ES=F", "side": "LONG", "entry_ts": "2026-04-01",
             "exit_ts": "2026-04-02", "net_pct": 0.5},                       # no tier
            {"symbol": "ES=F", "side": "LONG", "entry_ts": "2026-05-01",
             "exit_ts": "2026-05-02", "net_pct": 0.7, "tier": "pivot"},      # exit label
            {"symbol": "ES=F", "side": "LONG", "entry_ts": "2026-06-01",
             "exit_ts": "2026-06-02", "net_pct": 0.9, "tier": "bt"},         # synonym
        ]),
    ]
    recs = H.write_all_trades(rows, hub_dir=str(tmp_path))
    tiers = [r["tier"] for r in recs]
    assert tiers == ["BACKTEST", "PAPER_FORWARD", "LIVE_PAPER",
                     "BACKTEST", "BACKTEST", "BACKTEST"]
    assert all(t in H.ALL_TRADES_TIERS for t in tiers), "100% of rows must carry a canonical tier"
    assert H.trade_tier_counts([{"tier": x} for x in ["BACKTEST"] * 6])["BACKTEST"] == 6

    with open(os.path.join(str(tmp_path), "all_trades.csv"), newline="") as fh:
        csv_rows = list(csv.DictReader(fh))
<<<<<<< HEAD
<<<<<<< HEAD
    # The 14 identity/diagnostic columns keep their positional offsets; the leg
    # disclosure is APPENDED, never inserted, so existing positional consumers are safe.
    assert H.ALL_TRADES_COLS[13] == "tier"
    assert H.ALL_TRADES_COLS[14:] == ["symbol_legs", "legs_source"]
=======
    assert H.ALL_TRADES_COLS[-1] == "tier"
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    # The 14 identity/diagnostic columns keep their positional offsets; the leg
    # disclosure is APPENDED, never inserted, so existing positional consumers are safe.
    assert H.ALL_TRADES_COLS[13] == "tier"
    assert H.ALL_TRADES_COLS[14:] == ["symbol_legs", "legs_source", "legs_px"]
>>>>>>> origin/main
    assert all(r["tier"] for r in csv_rows), "no blank tier cell in the CSV"
