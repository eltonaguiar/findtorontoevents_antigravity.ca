"""Price-derivation diagnostics: a run must SAY why a row stayed unpriced.

The derivation (2026-12-09 CH-A2) is only useful if a failure is legible. These
tests pin the reason strings the caller logs, and prove the derivation itself is
unchanged: success still stamps prices, absence of a panel still publishes nothing.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tools.strategy_hub as H


def _fill(sym="SPY", gross=0.5, entry="2020-01-02", exit_="2020-01-02"):
    return {"symbol": sym, "side": "LONG", "entry_ts": entry, "exit_ts": exit_,
            "gross_pct": gross, "net_pct": gross - 0.08}


def test_absent_panel_is_reported_not_silent(monkeypatch):
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: None)
    diag = []
    out = H._derive_panel_prices([_fill() for _ in range(25)], diag)
    assert out is None
    assert any(r.startswith("skipped:") and "nopanel:SPY=25" in r for r in diag), diag


def test_success_records_derived_and_stamps_prices(monkeypatch):
    bar = {"open": 100.0, "close": 100.5, "adj_open": 100.0, "adj_close": 100.5}
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: {"2020-01-02": bar})
    trades = [_fill() for _ in range(25)]
    diag = []
    out = H._derive_panel_prices(trades, diag)
    assert out and out["n_derived"] == 25
    assert trades[0]["entry_px"] == 100.0 and trades[0]["exit_px"] == 100.5
    assert any(r.startswith("derived:25/25") for r in diag), diag


def test_gross_absent_is_reported(monkeypatch):
    bar = {"open": 100.0, "close": 101.0, "adj_open": 100.0, "adj_close": 101.0}
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: {"2020-01-02": bar})
    trades = [dict(_fill(), gross_pct=None) for _ in range(25)]
    diag = []
    out = H._derive_panel_prices(trades, diag)
    assert out is None
    assert any("nobars_or_nogross=25" in r for r in diag), diag


def test_share_below_threshold_names_the_gate(monkeypatch):
    # every fill's recorded return is impossible for this bar
    bar = {"open": 100.0, "close": 101.0, "adj_open": 100.0, "adj_close": 101.0}
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: {"2020-01-02": bar})
    trades = [_fill(gross=9.0) for _ in range(25)]
    diag = []
    out = H._derive_panel_prices(trades, diag)
    assert out is None
    assert any(r.startswith("share:0/25") for r in diag), diag


def test_no_diag_argument_still_works(monkeypatch):
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: None)
    assert H._derive_panel_prices([_fill() for _ in range(25)]) is None
