"""
Tests for shared/keyless_equity.py and its wiring into the picks-now screener.

Context: Yahoo quoteSummary now answers 401 Unauthorized to anonymous callers,
so yfinance `.info` — the analyst/fundamentals block picks_now scores on — is
empty. CNBC (batched quotes) and Nasdaq (analyst consensus) are the keyless
replacements. No network here: `_get` is stubbed.
"""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared import keyless_equity as ke


CNBC_PAYLOAD = {"FormattedQuoteResult": {"FormattedQuote": [
    {"symbol": "AAPL", "code": 0, "last": "352.27", "change": "-1.77", "change_pct": "-0.50%",
     "curmktstatus": "PRE_MKT", "last_time": "2026-12-09", "name": "Apple Inc"},
    {"symbol": "RY.TO", "code": 0, "last": "267.82", "change": "UNCH", "change_pct": "UNCH",
     "curmktstatus": "REG_MKT", "last_time": "2026-12-09", "name": "Royal Bank of Canada"},
    {"symbol": "NOTAREAL123", "code": 1, "last": None, "change_pct": None},
]}}

TARGET_PAYLOAD = {"data": {"consensusOverview": {
    "lowPriceTarget": 261.0, "highPriceTarget": 425.0, "priceTarget": 346.66,
    "buy": 15, "sell": 6, "hold": 8}}}

RATINGS_PAYLOAD = {"data": {"symbol": "aapl", "meanRatingType": "Hold",
                            "ratingsSummary": "Based on 29 analysts"}}

SUMMARY_PAYLOAD = {"data": {"summaryData": {
    "MarketCap": {"label": "Market Cap", "value": "5,076,062,108,236"},
    "Forward P/E": {"label": "Forward P/E", "value": "26.41"},
    "Sector": {"label": "Sector", "value": "Technology"},
    "PreviousClose": {"label": "Previous Close", "value": "$354.04"},
    "FiftTwoWeekHighLow": {"label": "52 Week High/Low", "value": "$360.83/$243.42"},
}}}


def _router(table):
    def fake(url, params=None, timeout=10):
        for key, payload in table.items():
            if key in url:
                return payload
        return None
    return fake


# ── CNBC ───────────────────────────────────────────────────────────────────

def test_cnbc_parses_batch_and_skips_unknown_symbols():
    ke.reset_budget(60)
    with patch.object(ke, "_get", _router({"quote.cnbc.com": CNBC_PAYLOAD})):
        q = ke.cnbc_quotes(["aapl", "RY.TO", "NOTAREAL123"])
    assert set(q) == {"AAPL", "RY.TO"}, "error rows must be dropped"
    assert q["AAPL"]["last"] == pytest.approx(352.27)
    assert q["AAPL"]["change_pct"] == pytest.approx(-0.5)
    assert q["AAPL"]["market_status"] == "PRE_MKT"
    assert q["RY.TO"]["change_pct"] is None, "UNCH must not become 0.0"


def test_cnbc_chunks_large_symbol_lists():
    ke.reset_budget(60)
    calls = []

    def fake(url, params=None, timeout=10):
        calls.append(url)
        return CNBC_PAYLOAD

    with patch.object(ke, "_get", fake):
        ke.cnbc_quotes([f"SYM{i}" for i in range(90)])
    assert len(calls) == 3, "90 symbols must go out in 3 requests of <=40"


def test_cnbc_returns_empty_when_budget_is_spent():
    ke.reset_budget(0)
    calls = []

    def fake(url, params=None, timeout=10):
        calls.append(url)
        return CNBC_PAYLOAD

    with patch.object(ke, "_get", fake):
        assert ke.cnbc_quotes(["AAPL"]) == {}
    assert calls == [], "no request may be made once the budget is spent"


# ── Nasdaq ─────────────────────────────────────────────────────────────────

def test_nasdaq_maps_consensus_to_yahoo_keys():
    ke.reset_budget(60)
    table = {"/analyst/AAPL/targetprice": TARGET_PAYLOAD,
             "/quote/AAPL/summary": SUMMARY_PAYLOAD}
    with patch.object(ke, "_get", _router(table)):
        info = ke.nasdaq_analyst_info("AAPL")
    assert info["targetMeanPrice"] == pytest.approx(346.66)
    assert info["targetHighPrice"] == pytest.approx(425.0)
    assert info["targetLowPrice"] == pytest.approx(261.0)
    assert info["numberOfAnalystOpinions"] == 29
    # (15*1 + 8*3 + 6*5) / 29 = 2.38 -> "buy" on Yahoo's 1-5 scale
    assert info["recommendationMean"] == pytest.approx(2.38)
    assert info["recommendationKey"] == "buy"
    assert info["marketCap"] == pytest.approx(5076062108236.0)
    assert info["forwardPE"] == pytest.approx(26.41)
    assert info["sector"] == "Technology"
    assert info["previousClose"] == pytest.approx(354.04)


def test_nasdaq_falls_back_to_mean_rating_when_targets_missing():
    ke.reset_budget(60)
    with patch.object(ke, "_get", _router({"/analyst/MSFT/ratings": RATINGS_PAYLOAD,
                                           "/quote/MSFT/summary": SUMMARY_PAYLOAD})):
        info = ke.nasdaq_analyst_info("MSFT")
    assert info["recommendationKey"] == "hold"
    assert info["recommendationMean"] == pytest.approx(3.0)


def test_nasdaq_returns_empty_for_unknown_ticker():
    ke.reset_budget(60)
    with patch.object(ke, "_get", lambda *a, **k: None):
        assert ke.nasdaq_analyst_info("ZZZZQQ") == {}


def test_nasdaq_caches_per_symbol():
    ke.reset_budget(60)
    calls = []

    def fake(url, params=None, timeout=10):
        calls.append(url)
        return TARGET_PAYLOAD if "targetprice" in url else SUMMARY_PAYLOAD

    with patch.object(ke, "_get", fake):
        first = ke.nasdaq_analyst_info("AAPL")
        n_after_first = len(calls)
        second = ke.nasdaq_analyst_info("AAPL")
    assert first == second
    assert len(calls) == n_after_first, "second call must hit the cache"


# ── wiring into picks_now ──────────────────────────────────────────────────

def test_picks_now_uses_nasdaq_when_yfinance_and_fmp_are_dead():
    from tools import picks_now_professional as pn

    class _DeadTicker:
        def __init__(self, *a, **k):
            pass

        @property
        def info(self):
            raise RuntimeError("401 Unauthorized")

    fixture = {"source": "nasdaq", "recommendationMean": 2.38,
               "recommendationKey": "buy", "targetMeanPrice": 346.66}

    with patch.object(pn.yf, "Ticker", _DeadTicker), \
         patch.object(pn, "FMP_API_KEY", ""), \
         patch.object(pn, "_nasdaq_info", return_value=fixture):
        info = pn.fetch_analyst_info_failover("AAPL")

    assert info["source"] == "nasdaq"
    assert info["recommendationMean"] == pytest.approx(2.38)


def test_picks_now_skips_keyless_equity_for_crypto_and_forex():
    from tools import picks_now_professional as pn

    with patch.object(pn, "_nasdaq_info") as nasdaq:
        assert pn.fetch_analyst_info_failover("BTC-USD") == {}
        assert pn.fetch_analyst_info_failover("EURUSD=X") == {}
    nasdaq.assert_not_called()


def test_fund_symbols_never_hit_yfinance_info():
    """SPY/IVV/VOO return 404 'No fundamentals data found' — 211 lines per run."""
    from tools import picks_now_professional as pn

    calls = []

    class _TrackingTicker:
        def __init__(self, sym, *a, **k):
            calls.append(sym)

        @property
        def info(self):
            calls.append("info")
            raise AssertionError("yfinance .info must not be called for a fund")

    with patch.object(pn.yf, "Ticker", _TrackingTicker), \
         patch.object(pn, "FMP_API_KEY", ""), \
         patch.object(pn, "_nasdaq_info", return_value={}):
        assert pn.fetch_analyst_info_failover("SPY") == {}
    assert calls == [], f"unexpected yfinance access for SPY: {calls}"


def test_yfinance_info_breaker_stops_after_repeated_failures():
    from tools import picks_now_professional as pn

    calls = []

    class _FailingTicker:
        def __init__(self, sym, *a, **k):
            calls.append(sym)

        @property
        def info(self):
            raise RuntimeError("401 Unauthorized")

    with patch.object(pn.yf, "Ticker", _FailingTicker), \
         patch.object(pn, "FMP_API_KEY", ""), \
         patch.object(pn, "_nasdaq_info", return_value={}), \
         patch.object(pn, "_YF_INFO_FAILS", 0), \
         patch.object(pn, "_YF_INFO_FAIL_LIMIT", 3):
        for _ in range(10):
            pn.fetch_analyst_info_failover("AAPL")

    assert len(calls) == 3, f"breaker let {len(calls)} yfinance calls through (limit 3)"


def test_fund_symbols_cover_every_etf_and_bond_ticker():
    """The skip list must be the same universe the screener scans, not a hand list."""
    from tools import picks_now_professional as pn

    expected = set(pn.UNIVERSE["ETF"]["tickers"]) | set(pn.UNIVERSE["BOND"]["tickers"])
    missing = expected - pn._FUND_SYMBOLS
    assert not missing, f"funds that would still hit Yahoo .info: {sorted(missing)[:10]}"
    assert pn._yahoo_fundamentals_allowed("SPY") is False
    assert pn._yahoo_fundamentals_allowed("AAPL") is True


def test_fundamentals_predicate_trips_after_failure_limit():
    from tools import picks_now_professional as pn

    assert pn._yahoo_fundamentals_allowed("AAPL") is True
    with patch.object(pn, "_YF_INFO_FAILS", pn._YF_INFO_FAIL_LIMIT):
        assert pn._yahoo_fundamentals_allowed("AAPL") is False


def test_insider_skip_covers_non_equity_classes():
    """Run #589 still logged 70 404s - every one a crypto -USD symbol, from insider_purchases."""
    from tools import picks_now_professional as pn

    for sym in ("BTC-USD", "ETH-USD", "EURUSD=X", "GC=F"):
        assert pn._class_for_symbol(sym) != "equity", sym
    assert pn._class_for_symbol("AAPL") == "equity"
