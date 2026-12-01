"""Regression tests for the outcome resolver's crypto price path.

2026-12-01: the hourly Outcome Resolver logged 30/30 unresolved picks as
"no price available" and wrote zero outcomes. Cause: on GitHub Actions every
Binance mirror returns HTTP 451, api_failover exhausts its chain and returns
None, and the resolver had no independent second source for crypto. Yahoo is
reachable from the runners and carries the same pairs, so it is now consulted
before the pick is declared unresolvable.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from alpha_engine import outcome_resolver as R  # noqa: E402


def test_yahoo_crypto_symbol_mapping():
    assert R._yahoo_crypto_symbol("NEARUSDT") == "NEAR-USD"
    assert R._yahoo_crypto_symbol("BTCUSDC") == "BTC-USD"
    assert R._yahoo_crypto_symbol("eth/usdt") == "ETH-USD"
    assert R._yahoo_crypto_symbol("BTC-USD") == "BTC-USD"
    # Not a pair we can map: leave it to the exchange path rather than guess.
    assert R._yahoo_crypto_symbol("TLT") is None


def test_crypto_falls_back_to_yahoo_when_exchanges_fail(monkeypatch):
    """All exchange providers down (the CI state) must still yield a price."""
    monkeypatch.setattr(R, "_HAS_FAILOVER", True)
    monkeypatch.setattr(R, "_failover_fetch_price", lambda sym: None)
    monkeypatch.setattr(R, "_fetch_yfinance_price", lambda sym: 3.3 if sym == "NEAR-USD" else None)

    price = R.fetch_price_for_pick({"symbol": "NEARUSDT", "category": "crypto"})
    assert price == 3.3, "resolver must consult Yahoo before declaring 'no price available'"


def test_exchange_price_still_wins(monkeypatch):
    """The fallback must not shadow a working exchange quote."""
    monkeypatch.setattr(R, "_HAS_FAILOVER", True)
    monkeypatch.setattr(R, "_failover_fetch_price", lambda sym: 9.99)
    monkeypatch.setattr(R, "_fetch_yfinance_price", lambda sym: 1.0)

    assert R.fetch_price_for_pick({"symbol": "NEARUSDT"}) == 9.99


def test_no_price_only_when_both_sources_fail(monkeypatch):
    monkeypatch.setattr(R, "_HAS_FAILOVER", True)
    monkeypatch.setattr(R, "_failover_fetch_price", lambda sym: None)
    monkeypatch.setattr(R, "_fetch_yfinance_price", lambda sym: None)

    assert R.fetch_price_for_pick({"symbol": "NEARUSDT"}) is None
