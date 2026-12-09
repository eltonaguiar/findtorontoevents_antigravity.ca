#!/usr/bin/env python3
"""A fill's instrument may come from the ROW's declared data_source - never from its name.

Measured 2026-12-09 on the 296-row board: 2,739 of 106,790 published fills carried no
instrument at all, so no price test applied to them and no per-symbol view could join
them. Eight rows declared a SINGLE yfinance series in their own `data_source`
("yfinance ES=F daily OHLC"), which is row metadata rather than a guess, so those fills
can name their instrument. A declaration naming two instruments is refused: one fill
carries one instrument, and choosing between two would be invention.

Run:
  python3 -m pytest tests/test_symbol_from_data_source.py -q
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import strategy_hub as H  # noqa: E402


def _row(ds):
    return {"id": "X", "data_source": ds}


def test_single_series_ohlc_is_stamped():
    f = {}
    assert H.derive_symbol_from_data_source(f, _row("yfinance ES=F daily OHLC")) is True
    assert (f["symbol"], f["symbol_source"]) == ("ES=F", "row.data_source")


def test_free_prefix_and_descriptor_variants():
    for ds, want in (
        ("free yfinance USO daily adjusted close (2020-2026)", "USO"),
        ("yfinance TLT daily OHLC", "TLT"),
        ("yahoo NQ=F daily close", "NQ=F"),
        ("yfinance IEF daily OHLC", "IEF"),
    ):
        f = {}
        assert H.derive_symbol_from_data_source(f, _row(ds)) is True, ds
        assert f["symbol"] == want, ds


def test_two_instrument_declarations_are_refused():
    for ds in (
        "yfinance TLT & IEF daily (2020-2026)",
        "yfinance LQD/HYG daily adjusted close (2020-2026)",
        "yfinance TIP/TLT daily adjusted close (2020-2026)",
        "yfinance BTC-USD/ETH-USD daily adjusted close (2020-2026)",
        "yfinance ^VIX and SPY daily (2020-2026)",
        "yfinance SOL/AVAX/LINK/XRP/DOGE-USD daily adjusted close (2020-2026)",
        "yfinance HG=F & GC=F daily (2020-2026)",
        "free yfinance ETF proxies GLD/SLV/CPER/USO/DBA daily adjusted close",
    ):
        f = {}
        assert H.derive_symbol_from_data_source(f, _row(ds)) is False, ds
        assert "symbol" not in f, ds


def test_no_series_declared_is_refused():
    for ds in (None, "", "yfinance (cached data/cache/hub_scan, real exchange bars)",
               "yfinance daily OHLC (TLT, HYG, IEF, SHY, ^TNX)", "yahoo finance"):
        f = {}
        assert H.derive_symbol_from_data_source(f, _row(ds)) is False, ds


def test_an_existing_symbol_is_never_replaced():
    f = {"symbol": "SPY"}
    assert H.derive_symbol_from_data_source(f, _row("yfinance TLT daily OHLC")) is False
    assert f["symbol"] == "SPY"
    assert "symbol_source" not in f


def test_n_a_symbol_counts_as_unnamed():
    f = {"symbol": "n/a"}
    assert H.derive_symbol_from_data_source(f, _row("yfinance TLT daily OHLC")) is True
    assert f["symbol"] == "TLT"


def test_missing_row_or_row_without_data_source():
    f = {}
    assert H.derive_symbol_from_data_source(f, {}) is False
    assert H.derive_symbol_from_data_source(f, {"data_source": 7}) is False
