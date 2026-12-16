"""Readers-first canonical label normalizer (board names, 2026-12-15).

Canonical vocabulary matches the DB ENUM: MEMECOIN (not MEME) + PENNY_STOCK.
This module is the READ-side normalizer: it maps any known alias onto the
canonical names so readers can compare across producers. It does NOT
rewrite any writer's output (writers are handled separately).

Canonical board names (2026-12-15 decision):
    MEMECOIN      (not MEME)
    PENNY_STOCK   (not PENNY, not CHEAP_STOCK(s))

Usage:
    from alpha_engine.asset_class_labels import normalize
    normalize("MEMECOIN")       # -> "MEMECOIN"
    normalize("cheap_stocks")   # -> "PENNY_STOCK"
    normalize("PENNY")          # -> "PENNY_STOCK"
"""
from __future__ import annotations

from typing import Optional

# alias -> canonical board name (readers-first)
_ALIAS_TO_BOARD = {
    "MEMECOIN": "MEMECOIN",
    "MEME_COIN": "MEMECOIN",
    "MEME_COINS": "MEMECOIN",
    "MEMECOIN_CRYPTO": "MEMECOIN",
    "MEMECOINS": "MEMECOIN",
    "MEME": "MEMECOIN",          # deprecated board alias -> canonical
    "Meme": "MEMECOIN",          # case variant -> canonical
    "meme": "MEMECOIN",          # case variant -> canonical
    "PENNY_STOCK": "PENNY_STOCK",
    "PENNY_STOCKS": "PENNY_STOCK",
    "PENNYSTOCK": "PENNY_STOCK",
    "PENNYSTOCKS": "PENNY_STOCK",
    "PENNY": "PENNY_STOCK",
    "PENNIES": "PENNY_STOCK",
    "CHEAP_STOCK": "PENNY_STOCK",
    "CHEAP_STOCKS": "PENNY_STOCK",
    "CHEAPSTOCK": "PENNY_STOCK",
    "CHEAPSTOCKS": "PENNY_STOCK",
    "STOCK": "EQUITY",           # align with tools.asset_class_canon
    "STOCKS": "EQUITY",          # align with tools.asset_class_canon
    "ETFS": "ETF",               # align with tools.asset_class_canon
    "ETF_FUND": "ETF",           # align with tools.asset_class_canon
    "FX": "FOREX",               # align with tools.asset_class_canon
    "FOREIGN_EXCHANGE": "FOREX", # align with tools.asset_class_canon
    "FUTURE": "FUTURES",         # align with tools.asset_class_canon
    "COMMODITIES": "COMMODITY",  # align with tools.asset_class_canon
    "BONDS": "BOND",             # align with tools.asset_class_canon
    "FIXED_INCOME": "BOND",      # align with tools.asset_class_canon
    "INDICES": "INDEX",          # align with tools.asset_class_canon
    "MUTUALFUND": "MUTUAL_FUND", # align with tools.asset_class_canon
    "MUTUAL_FUNDS": "MUTUAL_FUND", # align with tools.asset_class_canon
    "MF": "MUTUAL_FUND",         # align with tools.asset_class_canon
    "PREDICTION_MARKETS": "PREDICTION_MARKET", # align with tools.asset_class_canon
    "POLYMARKET": "PREDICTION_MARKET",         # align with tools.asset_class_canon
    "KALSHI": "PREDICTION_MARKET",             # align with tools.asset_class_canon
    "CRYPTOCURRENCY": "CRYPTO",                # align with tools.asset_class_canon
    "CRYPTO_CURRENCY": "CRYPTO",               # align with tools.asset_class_canon
    "LARGE_CAP_EQUITY": "EQUITY",              # align with tools.asset_class_canon
}

# asset classes that normalize() is not allowed to touch (identity)
_PASSTHROUGH = frozenset({
    "CRYPTO", "EQUITY", "ETF", "FOREX", "FUTURES", "COMMODITY",
    "BOND", "MUTUAL_FUND", "INDEX", "SPORTS", "PREDICTION_MARKET",
    "UNKNOWN",
})

BOARD_CLASSES = ("MEMECOIN", "PENNY_STOCK") + tuple(sorted(_PASSTHROUGH))


def normalize(label: Optional[str], default: str = "UNKNOWN") -> str:
    """Return the canonical board class name for any known alias.

    The normalization is case-insensitive and treats `-`/space/underscore
    separators interchangeably. Unknown labels pass through unchanged (or
    `default` when None/empty).
    """
    if not label:
        return default
    key = str(label).strip().upper().replace("-", "_").replace(" ", "_")
    key = key.replace("__", "_")
    if key in _PASSTHROUGH:
        return key
    return _ALIAS_TO_BOARD.get(key, key or default)


def is_meme(label: Optional[str]) -> bool:
    return normalize(label) == "MEMECOIN"


def is_penny_stock(label: Optional[str]) -> bool:
    return normalize(label) == "PENNY_STOCK"
