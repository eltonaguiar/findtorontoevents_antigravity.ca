"""Equity/ETF cross-check in live_pnl_tracker.fetch_price (mirrors the forex one).

2026-12-09: qa-market-validation kept going red on EQUITY/ETF stale prices
because tools/live_pnl_tracker.fetch_price relied exclusively on yfinance
for equities/ETFs, and yfinance intermittently returns None/0 or a
previousClose-stale tick on GitHub Actions runners. The equity failover
chain (alpha_engine.equity_price_failover.fetch_quote: Stooq first, then
Finnhub/Tiingo/TwelveData/AlphaVantage/FMP, yfinance last) already existed
but nothing in the tracker called it. These tests pin the bounded
cross-check semantics, mirroring tests/test_live_pnl_fx_drift.py: the
failover feed prices when yfinance has nothing usable or is stale-sized
off, agreeing feeds stay on yfinance, and implausible gaps keep yfinance
for the QA ledger to report rather than publishing a mapping error.
"""
import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location(
        "live_pnl_tracker", ROOT / "tools" / "live_pnl_tracker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_yfinance(price):
    tkr = types.SimpleNamespace(fast_info={"lastPrice": price}, info={})
    return types.SimpleNamespace(Ticker=lambda sym: tkr)


def _pin_failover(monkeypatch, price, source="stooq"):
    try:
        import alpha_engine.equity_price_failover as eq
    except Exception:                                  # pragma: no cover
        eq = types.ModuleType("alpha_engine.equity_price_failover")
        monkeypatch.setitem(sys.modules, "alpha_engine.equity_price_failover", eq)
    monkeypatch.setattr(
        eq, "fetch_quote",
        lambda ticker, use_cache=True: {"price": price, "source": source},
        raising=False)


def test_failover_prices_when_yfinance_returns_nothing(monkeypatch):
    """The GHA failure mode: yfinance fast_info empty, failover chain saves the run."""
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(None))
    _pin_failover(monkeypatch, 512.34)
    assert mod.fetch_price("AAPL", "EQUITY") == (512.34, "equity_failover:stooq")


def test_staleness_sized_gap_switches_to_the_independent_feed(monkeypatch):
    """yfinance pinned at previousClose ~0.75% off the feed: staleness, not drift."""
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(500.0))
    _pin_failover(monkeypatch, 503.75)
    assert mod.fetch_price("MSFT", "EQUITY") == (503.75, "equity_failover:stooq")


def test_agreeing_feeds_stay_on_yfinance(monkeypatch):
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(512.34))
    _pin_failover(monkeypatch, 512.40)
    assert mod.fetch_price("AAPL", "EQUITY") == (512.34, "yfinance")


def test_implausible_gap_keeps_yfinance(monkeypatch):
    """A failover quote >5% away is a mapping error, not staleness: never publish it."""
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(512.34))
    _pin_failover(monkeypatch, 4.12)
    assert mod.fetch_price("AAPL", "EQUITY") == (512.34, "yfinance")


def test_etf_uses_the_same_bounded_cross_check(monkeypatch):
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(None))
    _pin_failover(monkeypatch, 88.10)
    assert mod.fetch_price("SPY", "ETF") == (88.10, "equity_failover:stooq")


def test_both_feeds_fail_returns_none_with_reason(monkeypatch):
    mod = _mod()
    monkeypatch.setattr(mod, "yf", _fake_yfinance(None))
    _pin_failover(monkeypatch, None)
    assert mod.fetch_price("AAPL", "EQUITY") == (None, "yfinance+equity_failover failed")
