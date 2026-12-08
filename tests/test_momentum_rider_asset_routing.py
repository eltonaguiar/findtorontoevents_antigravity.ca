"""Equities must never be handed to the crypto klines providers.

Measured in production (2026-12-07, three workflows):
`[RIDER KLINES] CryptoCompare failed for AMD: HTTP Error 401: Unauthorized`.

The rider appended `USDT` to whatever symbol it received, so AMD became
`AMDUSDT` and was tried against Binance, KuCoin and CryptoCompare in turn. All
three cannot serve it, so the pick fell back to neutral defaults while the log
offered only a 401. These tests pin the routing decision, not the network.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "alpha_engine"))

mr = pytest.importorskip("momentum_rider_strategy")


class ProviderCalled(AssertionError):
    """Raised if any crypto provider is touched for a non-crypto symbol."""


@pytest.fixture
def no_network(monkeypatch):
    def boom(*args, **kwargs):
        raise ProviderCalled(f"crypto provider called with {args[:1]}")

    monkeypatch.setattr(mr, "fetch_binance_json", boom)
    monkeypatch.setattr(mr.urllib.request, "urlopen", boom)
    mr._SKIPPED_NON_CRYPTO.clear()
    return boom


@pytest.mark.parametrize("symbol", ["AMD", "SPY", "QUBT", "TSLA", "TLT", "ES=F"])
def test_non_crypto_symbols_never_reach_a_crypto_provider(symbol, no_network):
    assert mr._fetch_klines(symbol) == []


def test_forex_pair_is_not_suffixed_with_usdt(no_network):
    # `EURUSD=X` used to become `EURUSDUSDT` and be queried against Binance.
    assert mr._fetch_klines("EURUSD=X") == []


def test_skip_is_logged_once_per_symbol(no_network, capsys):
    mr._fetch_klines("AMD")
    mr._fetch_klines("AMD")
    mr._fetch_klines("SPY")
    out = capsys.readouterr().out
    assert out.count("skip AMD") == 1, "a 20-pick scan must not log 20 times"
    assert "skip SPY" in out
    assert "HTTP Error 401" not in out


def test_crypto_symbols_still_use_the_feeds(monkeypatch):
    calls = []

    def fake_binance(path):
        calls.append(path)
        return [[i, 1.0, 2.0, 0.5, 1.5, 10.0] for i in range(10)]

    monkeypatch.setattr(mr, "fetch_binance_json", fake_binance)
    candles = mr._fetch_klines("BTCUSDT")
    assert len(candles) == 10
    assert candles[0]["close"] == 1.5
    assert calls and "symbol=BTCUSDT" in calls[0]


def test_asset_classification_drives_the_decision():
    # The guard is only as good as the classifier it delegates to.
    assert mr.detect_asset_class("AMD") == "equity"
    assert mr.detect_asset_class("SPY") == "etf"
    assert mr.detect_asset_class("BTCUSDT") == "crypto"
    assert mr.detect_asset_class("ETH-USD") == "crypto"
