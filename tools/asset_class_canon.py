"""One canonical asset-class vocabulary (2026-12-15).

The estate writes `MEMECOIN` and reads `MEME`; it writes `PENNY_STOCK` and some
readers normalise to `PENNY`. That is how a measured class looks unmeasured: the
published board carried a `MEME` bucket with 10 legacy rows while the honest
intrabar bucket held 104 rows under `MEMECOIN`.

The canonical names are the ones the writers and the DB enum already use
(`build_clean_ledger_v2` asset_class enum, `intrabar_truth_by_class.json`).
Read-side alias resolution only: no producer's file is rewritten here.

Usage:
    from tools.asset_class_canon import canonical_class
    canonical_class("meme")        -> "MEMECOIN"
    canonical_class("PENNYSTOCK")  -> "PENNY_STOCK"
"""
from __future__ import annotations

from typing import Optional

# canonical -> the labels seen in the wild for it
ALIASES = {
    "CRYPTO": {"CRYPTO", "CRYPTOCURRENCY", "CRYPTO_CURRENCY"},
    "MEMECOIN": {"MEMECOIN", "MEME", "MEME_COIN", "MEMECOIN_CRYPTO", "MEME_COINS"},
    "EQUITY": {"EQUITY", "EQUITIES", "STOCK", "STOCKS", "LARGE_CAP_EQUITY"},
    "ETF": {"ETF", "ETFS", "ETF_FUND"},
    "FOREX": {"FOREX", "FX", "FOREIGN_EXCHANGE"},
    "FUTURES": {"FUTURES", "FUTURE"},
    "COMMODITY": {"COMMODITY", "COMMODITIES"},
    "BOND": {"BOND", "BONDS", "FIXED_INCOME"},
    "PENNY_STOCK": {"PENNY_STOCK", "PENNYSTOCK", "PENNYSTOCKS", "PENNY",
                    "PENNY_STOCKS", "CHEAP_STOCK", "CHEAP_STOCKS",
                    "CHEAPSTOCK", "CHEAPSTOCKS", "PENNIES"},
    "MUTUAL_FUND": {"MUTUAL_FUND", "MUTUALFUND", "MUTUAL_FUNDS", "MF"},
    "INDEX": {"INDEX", "INDICES"},
    "SPORTS": {"SPORTS"},
    "PREDICTION_MARKET": {"PREDICTION_MARKET", "PREDICTION_MARKETS", "POLYMARKET", "KALSHI"},
}

_LOOKUP = {alias: canon for canon, aliases in ALIASES.items() for alias in aliases}

CANONICAL_CLASSES = tuple(ALIASES)


def canonical_class(label: Optional[str], default: str = "UNKNOWN") -> str:
    """Return the canonical class name for any known alias."""
    if not label:
        return default
    key = str(label).strip().upper().replace("-", "_").replace(" ", "_")
    return _LOOKUP.get(key, key or default)


def is_alias(label: Optional[str]) -> bool:
    """True when `label` is a known spelling of some canonical class."""
    return canonical_class(label) in ALIASES
