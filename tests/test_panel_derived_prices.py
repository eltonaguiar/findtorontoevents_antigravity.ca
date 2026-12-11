#!/usr/bin/env python3
"""A ledger with no price column can still be priced from its own panel - provably.

CH-A2 publishes 1,602 SPY fills with `entry_px`/`exit_px` null and `gross_pct` on
every one, so `price_coverage` reported n_priced = 0 and the note said "no price
column at all". The row's own daily panel carries the open and the close of the very
bars the rule traded, and open->close reproduces all 1,602 recorded gross returns.

The rule that keeps this from becoming fabrication:

  * a fill is stamped only when the panel's own prices reproduce ITS recorded gross
    return within PANEL_PX_TOL_PP;
  * the convention must reproduce the ROW (>= 95% of comparable fills, >= 20 of
    them), and must beat every other convention or tie with one that prices every
    fill identically - one lucky bar cannot define a convention;
  * a published price is never overwritten, a row under the floor is left alone, and
    a row whose returns the panel cannot reproduce gets nothing at all;
  * net_pct / gross_pct / n are never touched (a derived price is evidence of the
    ledger's own return, not a new statistic).

Panel fixtures below use the raw `Date,open,high,low,close,volume` layout because the
positional reader `_panel_series()` misreads it; `_panel_ohlc()` reads by column name.

Run:
  python -m pytest tests/test_panel_derived_prices.py -q
"""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def panel_series(pairs):
    """{date: {open, close, adj_open, adj_close}} from [(date, open, close), ...]."""
    out = {}
    for d, op, cl in pairs:
        out[d] = {"open": op, "close": cl, "adj_open": op, "adj_close": cl}
    return out


def open_to_close_fills(n, symbol="SPY"):
    """n fills whose gross_pct is exactly the panel's open->close move."""
    fills, bars = [], []
    for i in range(n):
        d = "2020-01-%02d" % (i + 1)
        op, cl = 100.0 + i, 101.0 + i          # +~0.99% every day
        gross = (cl / op - 1.0) * 100.0
        bars.append((d, op, cl))
        fills.append({"symbol": symbol, "side": "LONG",
                      "entry_ts": d, "exit_ts": d,
                      "gross_pct": round(gross, 6), "net_pct": round(gross - 0.08, 6)})
    return fills, panel_series(bars)


def test_open_to_close_recovers_every_fill_and_coverage_counts_them(monkeypatch):
    fills, series = open_to_close_fills(30)
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series if sym == "SPY" else None)
    summary = H._derive_panel_prices(fills)
    assert summary and summary["n_derived"] == 30
    assert summary["convention"] == "open_to_close"
    assert all(f["entry_px"] > 0 and f["exit_px"] > 0 for f in fills)
    assert "derived from the row's SPY daily panel" in fills[0]["px_source"]
    # statistics untouched
    assert fills[0]["net_pct"] == round(fills[0]["gross_pct"] - 0.08, 6)
    cov = H._fill_price_coverage(fills)
    assert cov["n_priced"] == 30 and cov["n_unpriced"] == 0


def test_row_below_the_floor_is_left_alone(monkeypatch):
    fills, series = open_to_close_fills(H.PANEL_PX_ROW_MIN - 1)
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills) is None
    assert all(f.get("entry_px") is None for f in fills)


def test_a_fill_the_panel_cannot_reproduce_is_never_stamped(monkeypatch):
    fills, series = open_to_close_fills(30)
    fills[7]["gross_pct"] = fills[7]["gross_pct"] + 5.0     # contradicts the bar
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    summary = H._derive_panel_prices(fills)
    assert summary and summary["n_derived"] == 29
    assert fills[7].get("entry_px") is None
    assert fills[0]["entry_px"] is not None


def test_a_row_the_panel_does_not_reproduce_gets_nothing(monkeypatch):
    fills, series = open_to_close_fills(30)
    for f in fills:
        f["gross_pct"] = f["gross_pct"] + 3.0
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills) is None
    assert all(f.get("entry_px") is None for f in fills)


def test_no_symbol_or_no_panel_means_no_derivation(monkeypatch):
    fills, series = open_to_close_fills(30)
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: None)
    assert H._derive_panel_prices(fills) is None
    for f in fills:
        f.pop("symbol")
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills) is None


def test_existing_prices_are_never_overwritten(monkeypatch):
    fills, series = open_to_close_fills(30)
    for f in fills:
        f["entry_px"] = 1.0
        f["exit_px"] = 1.0
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills) is None
    assert all(f["entry_px"] == 1.0 and f["exit_px"] == 1.0 for f in fills)


def test_derivation_is_idempotent(monkeypatch):
    fills, series = open_to_close_fills(30)
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills)
    assert H._derive_panel_prices(fills) is None      # already priced


def test_short_side_sign_is_respected(monkeypatch):
    fills, series = open_to_close_fills(30)
    for f in fills:
        f["side"] = "SHORT"
        f["gross_pct"] = -f["gross_pct"]
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    summary = H._derive_panel_prices(fills)
    assert summary and summary["n_derived"] == 30


def test_constant_price_multiple_is_a_basis_tie_not_an_ambiguity(monkeypatch):
    """The adjusted twin reproduces every fill at a CONSTANT multiple -> accept the raw basis.

    tools/strategy_hub.py L2186-2197 (2026-12-09): a yfinance Adj Close series is the raw
    close times one factor per symbol, so a constant multiple is the same trade on a
    different PRICE BASIS rather than an ambiguity; the raw, price-only convention stamps
    the row and the tie is recorded in the summary. Refusing these was rejecting a fully
    determined derivation (CH-A2: 1,602/1,602 locally, zero in CI).
    """
    fills, series = open_to_close_fills(30)
    for d, row in series.items():
        row["adj_open"] = row["open"] * 2.0
        row["adj_close"] = row["close"] * 2.0
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    summary = H._derive_panel_prices(fills)
    assert summary is not None
    assert summary["convention"] == "open_to_close"
    assert summary["basis_tied"] and summary["basis_tied"][0]["price_multiple"] == 2.0
    assert all(f.get("entry_px") is not None for f in fills)


def test_varying_price_multiple_is_refused(monkeypatch):
    """A multiple that changes from fill to fill is NOT a basis: the row stays unstamped.

    This is the ambiguity the constant-multiple rule must not swallow - if the twin's
    ratio moves, the two series are not the same trade on another basis.
    """
    fills, series = open_to_close_fills(30)
    for i, d in enumerate(sorted(series)):
        row = series[d]
        m = 2.0 + 0.1 * i
        row["adj_open"] = row["open"] * m
        row["adj_close"] = row["close"] * m
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    assert H._derive_panel_prices(fills) is None
    assert all(f.get("entry_px") is None for f in fills)


def test_identical_prices_from_two_conventions_is_not_ambiguous(monkeypatch):
    """A flat-session fixture where open == close: the tie is harmless."""
    fills, series = open_to_close_fills(30)
    for f in fills:
        f["gross_pct"] = 0.0
    for d, row in series.items():
        row["close"] = row["open"]
        row["adj_open"] = row["open"]
        row["adj_close"] = row["open"]
    monkeypatch.setattr(H, "_panel_ohlc", lambda sym: series)
    summary = H._derive_panel_prices(fills)
    assert summary and summary["n_derived"] == 30


def test_panel_reader_is_header_aware(tmp_path, monkeypatch):
    p = tmp_path / "SPY_1d.csv"
    p.write_text("Date,open,high,low,close,volume\n"
                 "2020-01-02,10.0,11.0,9.0,10.5,100\n", encoding="utf-8")
    monkeypatch.setattr(H, "_PANEL_DIR", str(tmp_path))
    monkeypatch.setattr(H, "_PANEL_OHLC_CACHE", {})
    got = H._panel_ohlc("SPY")
    assert got and got["2020-01-02"]["open"] == 10.0
    assert got["2020-01-02"]["close"] == 10.5


def test_panel_reader_handles_adj_close_layout(tmp_path, monkeypatch):
    p = tmp_path / "AGG_1d.csv"
    p.write_text("Date,Adj Close,close,high,low,open,volume\n"
                 "2020-01-02,9.5,10.0,10.5,9.0,9.8,100\n", encoding="utf-8")
    monkeypatch.setattr(H, "_PANEL_DIR", str(tmp_path))
    monkeypatch.setattr(H, "_PANEL_OHLC_CACHE", {})
    got = H._panel_ohlc("AGG")
    assert got and got["2020-01-02"]["close"] == 10.0
    assert abs(got["2020-01-02"]["adj_close"] - 9.5) < 1e-9
