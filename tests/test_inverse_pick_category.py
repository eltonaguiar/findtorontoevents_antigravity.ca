"""Inverse mutations must not label every symbol "crypto".

`alpha_engine/inverse_strategies.py` builds inverse picks with
`pick.get("category", "crypto")`. Any source pick without a category therefore
became crypto regardless of symbol, and the inverse universe is not crypto-only.

Observed downstream (2026-12-07, `mysql-trading-sync`, green run):
    STOCKS#7 mistag override: symbol=RIOT upstream category=crypto but classifier=equity
    STOCKS#7 mistag override: symbol=TSLA upstream category=crypto but classifier=equity
    asset_class CRYPTO mistag corrected: symbol='NZDUSD=X' upstream=CRYPTO -> FOREX

The sync's override corrected the row, but every consumer that does not
re-classify inherits the wrong class — so the producer has to get it right.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "alpha_engine"))

inv = pytest.importorskip("inverse_strategies")


@pytest.mark.parametrize("symbol,expected", [
    ("RIOT", "equity"),
    ("TSLA", "equity"),
    ("AAPL", "equity"),
    ("VNQ", "etf"),
    ("SPY", "etf"),
    ("CADJPY=X", "forex"),
    ("NZDUSD=X", "forex"),
    ("YM=F", "futures"),
    # Silver futures: the classifier ranks commodity above futures by design,
    # so the assertion is "not crypto", not "futures".
    ("SI=F", "commodity"),
    ("BTCUSDT", "crypto"),
    ("ETHUSDT", "crypto"),
])
def test_symbol_decides_when_no_category_is_declared(symbol, expected):
    assert inv._derive_category({}, symbol) == expected


def test_declared_category_wins():
    # A producer that states its class is not overruled by the classifier.
    assert inv._derive_category({"category": "CRYPTO"}, "RIOT") == "crypto"
    assert inv._derive_category({"asset_class": "EQUITY"}, "BTCUSDT") == "equity"


def test_unclassifiable_symbol_still_defaults_to_crypto():
    # Preserves the old behaviour where it was harmless.
    assert inv._derive_category({}, "ZZZZZZZZ") == "crypto"
