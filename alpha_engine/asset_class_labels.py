"""Readers-first canonical label normalizer (2026-12-16, #2398).

<<<<<<< HEAD
The estate writes ``MEMECOIN`` / ``PENNY_STOCK`` (the DB enum in
``build_clean_ledger_v2`` and the measured ``intrabar_truth_by_class.json``
bucket both use those names). A second, contradictory normalizer in this module
used to map aliases onto the board names ``MEME`` / ``PENNY_STOCK``, so a class
could split into two buckets (a ``MEME`` bucket with 10 legacy rows next to the
honest ``MEMECOIN`` bucket with 104 rows).

There is now ONE canonical vocabulary: ``tools.asset_class_canon.canonical_class``.
This module delegates to it so the read-side and the write-side agree on
``MEMECOIN`` / ``PENNY_STOCK``. No producer's file is rewritten here.
=======
Canonical vocabulary matches the DB ENUM: MEMECOIN (not MEME) + PENNY_STOCK.
This module is the READ-side normalizer: it maps any known alias onto the
canonical names so readers can compare across producers. It does NOT
rewrite any writer's output (writers are handled separately).

Canonical board names (2026-12-15 decision):
    MEMECOIN      (not MEME)
    PENNY_STOCK   (not PENNY, not CHEAP_STOCK(s))
>>>>>>> 9d6217bfda15 (fix(#2398): align test expectations to canonical MEMECOIN vocabulary)

Usage:
    from alpha_engine.asset_class_labels import normalize
    normalize("MEMECOIN")       # -> "MEMECOIN"
<<<<<<< HEAD
    normalize("MEME")           # -> "MEMECOIN"
=======
>>>>>>> 9d6217bfda15 (fix(#2398): align test expectations to canonical MEMECOIN vocabulary)
    normalize("cheap_stocks")   # -> "PENNY_STOCK"
    normalize("PENNY")          # -> "PENNY_STOCK"
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

<<<<<<< HEAD
# Allow both `python path/to/file.py` and `python -m alpha_engine.asset_class_labels`.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
=======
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
}
>>>>>>> 9d6217bfda15 (fix(#2398): align test expectations to canonical MEMECOIN vocabulary)

from tools.asset_class_canon import CANONICAL_CLASSES, canonical_class  # noqa: E402

<<<<<<< HEAD
# The canonical classes this module guarantees (single source of truth).
BOARD_CLASSES = tuple(CANONICAL_CLASSES)
=======
BOARD_CLASSES = ("MEMECOIN", "PENNY_STOCK") + tuple(sorted(_PASSTHROUGH))
>>>>>>> 9d6217bfda15 (fix(#2398): align test expectations to canonical MEMECOIN vocabulary)


def normalize(label: Optional[str], default: str = "UNKNOWN") -> str:
    """Return the canonical class name for any known alias.

    Delegates to :func:`tools.asset_class_canon.canonical_class` so ``MEME`` and
    ``MEMECOIN`` both resolve to ``MEMECOIN`` and the two former modules can no
    longer disagree. The normalization is case-insensitive and treats
    ``-``/space/underscore separators interchangeably. Unknown labels pass
    through unchanged (or ``default`` when None/empty).
    """
    return canonical_class(label, default=default)


def is_meme(label: Optional[str]) -> bool:
    return normalize(label) == "MEMECOIN"


def is_penny_stock(label: Optional[str]) -> bool:
    return normalize(label) == "PENNY_STOCK"
