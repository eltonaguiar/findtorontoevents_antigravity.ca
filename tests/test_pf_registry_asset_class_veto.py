"""Asset-class precedence for the canonical PF registry.

`tools/build_pf_registry._asset_class` is the class every /audit PF tile is
grouped by. It used to honour an upstream ``asset_class``/``category`` label
verbatim, so a buggy emitter stamping ``CRYPTO`` on ``NZDUSD=X`` published a
forex pair inside the CRYPTO book (buffy P5: strategy
``forex_zscore_200d_fade``, n=1, pnl 0.045068) and inflated crypto WR/PF.

The fix mirrors `audit_trail/backfill_local_sources.derive_asset_class`
(2026-12-06): ``CRYPTO`` is the one label a symbol can disprove, so it is
vetoed when the canonical classifier resolves the symbol to a different,
known class. Every other upstream label keeps its existing precedence, and
bare tickers the classifier has never seen keep their CRYPTO label.

Pinned here so the veto cannot silently regress in either direction:
  * forex/futures/ETF/bond symbols can never re-enter the CRYPTO book
  * genuine crypto (``BTCUSDT``, ``ETH-USD``) and bare codes (``ADA``) stay
    CRYPTO — the failure mode of over-correcting is worse than the symptom
"""

from __future__ import annotations

import pytest

import tools.build_pf_registry as bpr


@pytest.mark.parametrize(
    "symbol",
    ["NZDUSD=X", "NZDUSD", "EURUSD=X", "EUR-USD", "GBPUSD=X", "USDJPY=X"],
)
def test_crypto_tag_on_forex_symbol_is_vetoed(symbol: str) -> None:
    assert bpr._asset_class({"symbol": symbol, "asset_class": "CRYPTO"}) == "FOREX"


def test_crypto_tag_on_futures_symbol_is_vetoed() -> None:
    assert bpr._asset_class({"symbol": "6E=F", "asset_class": "CRYPTO"}) == "FUTURES"


@pytest.mark.parametrize("symbol", ["SPY", "QQQ", "IWM"])
def test_crypto_tag_on_etf_symbol_is_vetoed(symbol: str) -> None:
    assert bpr._asset_class({"symbol": symbol, "asset_class": "CRYPTO"}) == "ETF"


@pytest.mark.parametrize("symbol", ["TLT", "IEF", "SHY"])
def test_crypto_tag_on_bond_symbol_is_vetoed(symbol: str) -> None:
    assert bpr._asset_class({"symbol": symbol, "asset_class": "CRYPTO"}) == "BOND"


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETH-USD", "SOL-USD", "XRPUSDT"])
def test_genuine_crypto_keeps_crypto(symbol: str) -> None:
    assert bpr._asset_class({"symbol": symbol, "asset_class": "CRYPTO"}) == "CRYPTO"


@pytest.mark.parametrize("symbol", ["ADA", "SOL", "PEPE"])
def test_bare_ticker_keeps_crypto(symbol: str) -> None:
    """The canonical classifier returns "unknown" for bare codes.

    Vetoing those would flip real crypto rows OUT of the CRYPTO book — the
    opposite failure — so an unproved symbol must leave the label alone.
    """
    assert bpr._asset_class({"symbol": symbol, "asset_class": "CRYPTO"}) == "CRYPTO"


def test_category_forex_without_asset_class_is_forex() -> None:
    assert bpr._asset_class({"symbol": "NZDUSD=X", "category": "forex"}) == "FOREX"


def test_non_crypto_labels_keep_their_precedence() -> None:
    """Only CRYPTO is vetoed: hand-stamped ETF/BOND labels pass through."""
    assert bpr._asset_class({"symbol": "SPY", "asset_class": "etf"}) == "ETF"
    assert bpr._asset_class({"symbol": "IEF", "asset_class": "etf"}) == "ETF"
    assert bpr._asset_class({"symbol": "ZN=F", "category": "bond"}) == "BOND"


def test_unknown_label_falls_through_to_symbol_classifier() -> None:
    assert bpr._asset_class({"symbol": "NZDUSD=X", "asset_class": "UNKNOWN"}) == "FOREX"
