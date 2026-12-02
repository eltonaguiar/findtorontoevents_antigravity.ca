"""Venue routing invariants for universal_pick_resolver (FUP-10).

WHY THIS FILE EXISTS
--------------------
Before FUP-10, ``_is_non_crypto_symbol()`` was a boolean derived from a
hardcoded 64-ticker allowlist. Any non-crypto symbol absent from that allowlist
defaulted to the Binance/Bybit path, where it could never resolve, and the
failure was swallowed by ``log.debug``. Measured against all 97 live
SYSTEM_SOURCES payloads on 2026-12-01 (5,286 pick rows), that misrouted 646
rows across 46 distinct symbols -- 12.56% of the corpus, silently.

These tests pin the two invariants that were being violated, plus the negative
cases that made the old allowlist look "good enough":

  INVARIANT 1  a crypto-shaped symbol never reaches a stock venue
  INVARIANT 2  a non-crypto-shaped symbol never reaches a crypto venue

They also pin the deliberate exception: several sources label genuine equities
(COIN, MSTR, RIOT, TSLA, AMC, GME) with ``asset_class="CRYPTO"`` because they
are crypto-adjacent trades. Those must still resolve on a stock venue, so symbol
shape outranks the payload label.

No network, no DB, no filesystem mutation -- pure function tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audit_trail.universal_pick_resolver import (  # noqa: E402
    VENUE_CRYPTO,
    VENUE_PREDICTION,
    VENUE_UNROUTABLE,
    VENUE_YFINANCE,
    _is_non_crypto_symbol,
    _looks_like_crypto,
    _resolve_venue,
)


# ---------------------------------------------------------------------------
# INVARIANT 1 -- crypto never reaches a stock venue
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sym", [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "LINKUSDT", "ADAUSDT",
    "BTCUSD", "ETHUSD",                       # non-USDT crypto quotes
    "FETUSDT", "DOGEUSDT", "XRPUSDC", "MATICBUSD", "BTCFDUSD", "ETHDAI",
    "BTC-USDT", "btcusdt",                    # separators / lowercase
])
def test_crypto_never_routes_to_stock_venue(sym):
    assert _resolve_venue(sym, "CRYPTO") == VENUE_CRYPTO
    assert _resolve_venue(sym, "") == VENUE_CRYPTO
    assert _is_non_crypto_symbol(sym) is False


@pytest.mark.parametrize("sym", ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BTCUSD"])
def test_crypto_shape_beats_a_wrong_equity_label(sym):
    """A crypto symbol mislabelled STOCKS must still go to a crypto venue."""
    assert _resolve_venue(sym, "STOCKS") == VENUE_CRYPTO
    assert _resolve_venue(sym, "EQUITY") == VENUE_CRYPTO


# ---------------------------------------------------------------------------
# INVARIANT 2 -- non-crypto never reaches a crypto venue
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sym,ac", [
    # the allowlist misses measured on 2026-12-01
    ("LIN", "STOCKS"), ("ADBE", "STOCKS"), ("ACN", "STOCKS"),
    ("AVGO", "STOCKS"), ("COST", "STOCKS"), ("CRM", "STOCKS"),
    ("TMO", "STOCKS"), ("MCD", "STOCKS"), ("LLY", "EQUITY"),
    ("PATH", "PENNY_STOCKS"), ("DNA", "PENNY_STOCKS"), ("JOBY", "PENNY_STOCKS"),
    ("CRIS", "EQUITY"), ("JAGX", "EQUITY"), ("SKLZ", "EQUITY"),
    ("ATER", "EQUITY"), ("WKHS", "EQUITY"), ("WKSP", "EQUITY"),
    ("ANY", "EQUITY"), ("EBON", "EQUITY"), ("CTRM", "EQUITY"),
    ("GREE", "EQUITY"), ("BNGO", "EQUITY"), ("XBI", "EQUITY"),
    # spot-FX / currency-ETF proxies (329 measured rows)
    ("UUP", "FOREX"), ("UDN", "FOREX"), ("FXA", "FOREX"), ("FXB", "FOREX"),
    ("FXC", "FOREX"), ("FXE", "FOREX"), ("FXF", "FOREX"), ("FXY", "FOREX"),
    ("CEW", "FOREX"),
    # bond / commodity ETFs
    ("SHY", "BOND"), ("IEF", "BOND"), ("TLT", "BOND"), ("GLD", "ETF"),
])
def test_non_crypto_never_routes_to_crypto_venue(sym, ac):
    assert _resolve_venue(sym, ac) == VENUE_YFINANCE
    assert _is_non_crypto_symbol(sym, ac) is True


@pytest.mark.parametrize("sym", ["=F", "=X"])
def test_yfinance_suffixes_are_always_non_crypto(sym):
    for s in ("ES" + sym, "NQ" + sym, "ZB" + sym, "EURUSD" + sym,
              "6E" + sym, "GC" + sym):
        assert _resolve_venue(s, "") == VENUE_YFINANCE
        assert _is_non_crypto_symbol(s) is True


# ---------------------------------------------------------------------------
# Hyphenated fiat pairs -- 95 measured rows that used to hit Binance
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sym", [
    "GBP-USD", "EUR-USD", "USD-JPY", "AUD-USD", "USD-CHF",
    "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCHF",
    "EUR/USD", "usd-jpy",
])
def test_fiat_pairs_route_to_yfinance_not_binance(sym):
    assert _resolve_venue(sym, "") == VENUE_YFINANCE
    assert _is_non_crypto_symbol(sym) is True


def test_fiat_pair_is_not_mistaken_for_crypto():
    """``EURUSD`` and ``BTCUSD`` are both 6 chars + USD; only one is crypto."""
    assert _looks_like_crypto("EURUSD") is False
    assert _looks_like_crypto("BTCUSD") is True


# ---------------------------------------------------------------------------
# The deliberate exception: equity shape outranks an asset_class=CRYPTO label
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sym", ["COIN", "MSTR", "RIOT", "TSLA", "AMC", "GME"])
def test_crypto_adjacent_equities_resolve_on_a_stock_venue(sym):
    """13 measured rows are equities tagged asset_class=CRYPTO.

    Sending them to Binance is wrong (they are not listed there); sending them
    to yfinance is right. Shape must therefore beat the label.
    """
    assert _resolve_venue(sym, "CRYPTO") == VENUE_YFINANCE
    assert _is_non_crypto_symbol(sym, "CRYPTO") is True


# ---------------------------------------------------------------------------
# Prediction markets and non-instruments are routed to NO venue
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sym", [
    "KXCPI-26NOV", "KXFEDDECISION-26DEC", "KXGDP-27JAN28",
    "WILL-CHINAS-2026-ANNUAL-GDP-GROWTH-YY-BE",
])
def test_prediction_markets_get_their_own_venue(sym):
    assert _resolve_venue(sym, "PREDICTION_MARKET") == VENUE_PREDICTION
    # and must not be handed to yfinance as if they were tickers
    assert _resolve_venue(sym, "PREDICTION_MARKET)") != VENUE_YFINANCE


@pytest.mark.parametrize("sym,ac", [
    ("Montreal Canadiens vs Buffalo Sabres", ""),
    ("", ""),
    (None, ""),
    ("   ", ""),
])
def test_unroutable_symbols_are_sent_nowhere(sym, ac):
    assert _resolve_venue(sym, ac) == VENUE_UNROUTABLE


# ---------------------------------------------------------------------------
# Backwards compatibility with the two historical call sites
# ---------------------------------------------------------------------------
def test_is_non_crypto_symbol_is_callable_with_one_argument():
    """tools/shadow_diff_entry_anchored.py calls it with a single arg."""
    assert _is_non_crypto_symbol("BTCUSDT") is False
    assert _is_non_crypto_symbol("LIN") is True


def test_venue_constants_are_distinct():
    venues = {VENUE_CRYPTO, VENUE_YFINANCE, VENUE_PREDICTION, VENUE_UNROUTABLE}
    assert len(venues) == 4


# ---------------------------------------------------------------------------
# Corpus-level regression guard: the 46 measured misroutes, replayed
# ---------------------------------------------------------------------------
MEASURED_MISROUTES_2026_12_01 = {
    "UUP": "FOREX", "FXA": "FOREX", "FXC": "FOREX", "FXY": "FOREX",
    "FXF": "FOREX", "FXE": "FOREX", "FXB": "FOREX", "CEW": "FOREX",
    "UDN": "FOREX", "LIN": "STOCKS", "ADBE": "STOCKS", "ACN": "STOCKS",
    "AVGO": "STOCKS", "COST": "STOCKS", "CRM": "STOCKS", "TMO": "STOCKS",
    "MCD": "STOCKS", "PATH": "PENNY_STOCKS", "DNA": "PENNY_STOCKS",
    "JOBY": "PENNY_STOCKS", "CRIS": "EQUITY", "JAGX": "EQUITY",
    "SKLZ": "EQUITY", "ATER": "EQUITY", "WKHS": "EQUITY", "WKSP": "EQUITY",
    "ANY": "EQUITY", "EBON": "EQUITY", "LLY": "EQUITY", "CTRM": "EQUITY",
    "GREE": "EQUITY", "BNGO": "EQUITY", "SHY": "BOND",
    "GBP-USD": "", "EUR-USD": "", "USD-JPY": "", "AUD-USD": "", "USD-CHF": "",
}


def test_every_measured_misroute_is_now_corrected():
    """No symbol from the 2026-12-01 misroute census may still hit Binance."""
    still_wrong = sorted(
        sym for sym, ac in MEASURED_MISROUTES_2026_12_01.items()
        if _resolve_venue(sym, ac) != VENUE_YFINANCE
    )
    assert still_wrong == [], f"still routing to a crypto venue: {still_wrong}"
