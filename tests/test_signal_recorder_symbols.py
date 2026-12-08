"""A symbol that does not resolve must fail the recorder, not whisper.

Measured 2026-12-07 (`signal-recorder`, green run):
    MATICUSDT/1h: Exchange or symbol not found.
    MATICUSDT/4h: Exchange or symbol not found.
    MATICUSDT/1d: Exchange or symbol not found.

MATIC was renamed to POL, and the recorder treated the resulting failure as an
ordinary per-timeframe error: it was appended to `stats["errors"]`, the script
exited 0, and nothing indicated that a tracked symbol had silently produced no
data for months.
"""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

tv = pytest.importorskip("signal_recorder.tv_technicals")

TIMEFRAMES = types.SimpleNamespace(
    INTERVAL_1_HOUR="1h", INTERVAL_4_HOURS="4h",
    INTERVAL_1_DAY="1d", INTERVAL_1_WEEK="1w",
)


class FakeAnalysis:
    summary = {"RECOMMENDATION": "BUY", "BUY": 10, "SELL": 2, "NEUTRAL": 5}
    indicators = {"RSI": 55, "MACD.macd": 0.1, "EMA20": 1.0,
                  "SMA50": 1.0, "close": 100.0}


@pytest.fixture
def fake_tv(monkeypatch):
    """Drive fetch_tv_technicals without the tradingview-ta package."""
    monkeypatch.setattr(tv, "_HAS_TV_TA", True)
    # `Interval` and `TA_Handler` only exist when tradingview-ta is installed;
    # the CI test job does not install it, so create them here.
    monkeypatch.setattr(tv, "Interval", TIMEFRAMES, raising=False)
    monkeypatch.setattr(tv, "get_db", lambda: types.SimpleNamespace(close=lambda: None))
    logged = []
    monkeypatch.setattr(tv, "log_signal", lambda *a, **k: logged.append(k))
    monkeypatch.setattr(tv, "FOREX_SYMBOLS", {})
    monkeypatch.setattr(tv, "STOCK_SYMBOLS", {})
    return logged


def handler_failing_for(delisted, one_timeframe=None):
    class H:
        def __init__(self, symbol, screener, exchange, interval):
            self.symbol = symbol
            self.interval = interval

        def get_analysis(self):
            if self.symbol in delisted:
                raise RuntimeError("Exchange or symbol not found.")
            if one_timeframe and (self.symbol, self.interval) == one_timeframe:
                raise RuntimeError("transient network error")
            return FakeAnalysis()

    return H


def test_pol_replaces_matic_in_the_tracked_universe():
    assert "POLUSDT" in tv.CRYPTO_SYMBOLS
    assert "MATICUSDT" not in tv.CRYPTO_SYMBOLS


def test_symbol_that_never_resolves_is_reported_unresolved(fake_tv, monkeypatch):
    monkeypatch.setattr(tv, "CRYPTO_SYMBOLS", {
        "MATICUSDT": {"screener": "crypto", "exchange": "BINANCE"},
        "BTCUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    })
    monkeypatch.setattr(tv, "TA_Handler", handler_failing_for({"MATICUSDT"}),
                        raising=False)

    stats = tv.fetch_tv_technicals()

    assert stats["unresolved_symbols"] == ["MATICUSDT"]
    assert tv.exit_code_for(stats) == 1, "a dead symbol must not exit 0"


def test_single_timeframe_failure_is_not_called_unresolved(fake_tv, monkeypatch):
    monkeypatch.setattr(tv, "CRYPTO_SYMBOLS", {
        "ETHUSDT": {"screener": "crypto", "exchange": "BINANCE"},
    })
    monkeypatch.setattr(tv, "TA_Handler",
                        handler_failing_for(set(), ("ETHUSDT", "1h")), raising=False)

    stats = tv.fetch_tv_technicals()

    assert stats["unresolved_symbols"] == []
    assert tv.exit_code_for(stats) == 0


def test_recording_nothing_exits_non_zero():
    # A recorder that records nothing is broken even if no symbol is delisted.
    assert tv.exit_code_for({"signals_logged": 0, "unresolved_symbols": []}) == 1


def test_healthy_run_exits_zero():
    assert tv.exit_code_for({"signals_logged": 42, "unresolved_symbols": []}) == 0
