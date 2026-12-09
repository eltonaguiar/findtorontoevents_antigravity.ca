"""
delisted_symbols.py — shared blocklist of delisted / renamed equity tickers.

Kept as a thin re-export so existing imports (`from delisted_symbols import
filter_delisted`) keep working. The single source of truth is now
`shared/delisted_symbols.json` + `shared/symbol_hygiene.py`, which every price
path uses — see shared/symbol_hygiene.py for why.

Scanner seed/watchlist lists should be filtered through `filter_delisted()`
before being passed to `yfinance.download()`, so no request is made for a
symbol Yahoo cannot resolve.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from shared.symbol_hygiene import (  # noqa: E402  (path bootstrap above)
    DELISTED_SYMBOLS as _DELISTED,
    filter_delisted,
    is_delisted,
)

# Symbol -> reason, verified against the Yahoo chart endpoint before commit.
DELISTED_SYMBOLS: dict[str, str] = dict(_DELISTED)

__all__ = ["DELISTED_SYMBOLS", "is_delisted", "filter_delisted"]
