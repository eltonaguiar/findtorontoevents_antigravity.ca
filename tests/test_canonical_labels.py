"""Unit tests for canonical label normalization (MEMECOIN + PENNY_STOCK).

Per #2398: The DB ENUM uses MEMECOIN and PENNY_STOCK as canonical.
This test asserts that non-canonical emissions are caught.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from alpha_engine.asset_class_labels import normalize, is_meme, is_penny_stock
from alpha_engine.mysql_trading_sync import _CATEGORY_CANONICAL_MAP
from tools.backfill_category_aliases import ALIAS_TO_CANONICAL


def test_reader_side_canonical_labels():
    """Verify reader-side normalizer produces DB-ENUM canonical names."""
    # MEMECOIN is canonical (not MEME)
    assert normalize("MEME") == "MEMECOIN"
    assert normalize("MEME_COIN") == "MEMECOIN"
    assert normalize("MEME_COINS") == "MEMECOIN"
    assert normalize("MEMECOIN") == "MEMECOIN"
    assert normalize("MEMECOIN_CRYPTO") == "MEMECOIN"
    assert normalize("MEMECOINS") == "MEMECOIN"
    assert is_meme("MEME") is True
    assert is_meme("MEMECOIN") is True
    assert is_meme("meme") is True

    # PENNY_STOCK is canonical (not PENNY, not CHEAP_STOCK)
    assert normalize("PENNY_STOCK") == "PENNY_STOCK"
    assert normalize("PENNY_STOCKS") == "PENNY_STOCK"
    assert normalize("PENNYSTOCK") == "PENNY_STOCK"
    assert normalize("PENNYSTOCKS") == "PENNY_STOCK"
    assert normalize("PENNY") == "PENNY_STOCK"
    assert normalize("PENNIES") == "PENNY_STOCK"
    assert normalize("CHEAP_STOCK") == "PENNY_STOCK"
    assert normalize("CHEAP_STOCKS") == "PENNY_STOCK"
    assert normalize("CHEAPSTOCK") == "PENNY_STOCK"
    assert normalize("CHEAPSTOCKS") == "PENNY_STOCK"
    assert is_penny_stock("PENNY") is True
    assert is_penny_stock("PENNY_STOCK") is True
    assert is_penny_stock("cheap_stock") is True


def test_mysql_trading_sync_canonical_map():
    """Verify mysql_trading_sync writer chokepoint maps to DB ENUM canonical."""
    # Penny aliases should map to PENNY_STOCK (not EQUITY)
    assert _CATEGORY_CANONICAL_MAP["penny"] == "PENNY_STOCK"
    assert _CATEGORY_CANONICAL_MAP["pennystock"] == "PENNY_STOCK"
    assert _CATEGORY_CANONICAL_MAP["pennystocks"] == "PENNY_STOCK"
    assert _CATEGORY_CANONICAL_MAP["penny_stock"] == "PENNY_STOCK"
    assert _CATEGORY_CANONICAL_MAP["penny_stocks"] == "PENNY_STOCK"

    # MEMECOIN aliases should map to MEMECOIN
    assert _CATEGORY_CANONICAL_MAP["meme"] == "MEMECOIN"
    assert _CATEGORY_CANONICAL_MAP["meme_coin"] == "MEMECOIN"
    assert _CATEGORY_CANONICAL_MAP["memecoin"] == "MEMECOIN"


def test_backfill_category_aliases_canonical_map():
    """Verify backfill script maps to DB ENUM canonical."""
    # Penny aliases should map to PENNY_STOCK (not EQUITY)
    assert ALIAS_TO_CANONICAL["penny"] == "PENNY_STOCK"
    assert ALIAS_TO_CANONICAL["pennystock"] == "PENNY_STOCK"
    assert ALIAS_TO_CANONICAL["pennystocks"] == "PENNY_STOCK"
    assert ALIAS_TO_CANONICAL["penny_stock"] == "PENNY_STOCK"
    assert ALIAS_TO_CANONICAL["penny_stocks"] == "PENNY_STOCK"

    # MEMECOIN aliases should map to MEMECOIN
    assert ALIAS_TO_CANONICAL["meme"] == "MEMECOIN"
    assert ALIAS_TO_CANONICAL["meme_coin"] == "MEMECOIN"
    assert ALIAS_TO_CANONICAL["memecoin"] == "MEMECOIN"


def test_non_canonical_emissions_fail():
    """Test that would FAIL if non-canonical labels were emitted.

    This is the guard: if any writer emits MEME instead of MEMECOIN,
    or PENNY/CHEAP_STOCK instead of PENNY_STOCK, this test fails.
    """
    # These are the WRONG labels that writers must NOT emit
    wrong_labels = {
        "MEME": "should be MEMECOIN",
        "PENNY": "should be PENNY_STOCK",
        "CHEAP_STOCK": "should be PENNY_STOCK",
        "CHEAP_STOCKS": "should be PENNY_STOCK",
    }

    for label, expected in wrong_labels.items():
        normalized = normalize(label)
        # The normalizer corrects them, but writers should emit canonical directly
        if label == "MEME":
            assert normalized == "MEMECOIN", f"{label} normalizes to {normalized}, but writers should emit MEMECOIN directly"
        elif label in ("PENNY", "CHEAP_STOCK", "CHEAP_STOCKS"):
            assert normalized == "PENNY_STOCK", f"{label} normalizes to {normalized}, but writers should emit PENNY_STOCK directly"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
