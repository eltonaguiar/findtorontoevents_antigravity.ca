"""shared.symbol_hygiene — one place that decides what Yahoo ticker a symbol means.

Why this exists
---------------
The GHA findings tracker showed ~100 `Quote not found for symbol:` lines per 48h
across forward-tracking-v2, outcome-resolver, multi-asset-scanner, the
torontoevent/riseoftheclaw deployments and alpha-engine-*. Every one of them was
a symbol that cannot exist on Yahoo: a delisted equity still sitting in a
committed universe list, a metal quoted as `XAUUSD`, a coin id carrying its
exchange artefact suffix (`POPCAT1-USD`), a futures contract that had `-USD`
appended, or an equity (`SNDL-USD`) priced as a crypto pair. The fetch code
caught the 404, so no run went red — the data for those symbols was simply
never there.

This module is the single answer to three questions:

    normalize_symbol("XAUUSD")      -> "GC=F"      (what Yahoo wants)
    normalize_symbol("NKLA")        -> None        (never ask; fetch nothing)
    asset_class("SNDL-USD")         -> "equity"    (route out of the crypto path)

Data is committed next to this file:

    symbol_aliases.json    renamed / re-ticketed / mis-mapped symbols -> working ticker
    delisted_symbols.json  symbols that 404 on Yahoo -> reason

Both are verified against the Yahoo chart endpoint (HTTP 200 + non-empty
result); see the `_meta` block in each file. Nothing here is a guess.

Usage
-----
    from shared.symbol_hygiene import (
        normalize_symbol, is_delisted, filter_delisted, asset_class,
    )

    ticker = normalize_symbol(raw)
    if ticker is None:          # delisted / unsupported -> make no request at all
        return None
    universe = filter_delisted(raw_symbols)   # before yf.download(...)

Scripts that run with a subdirectory as CWD (GitHub Actions `working-directory:`)
should use the import fallback documented in the consumers:

    try:
        from shared.symbol_hygiene import normalize_symbol
    except ImportError:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from shared.symbol_hygiene import normalize_symbol
"""

from __future__ import annotations

import json
import os
import re
from typing import Iterable, Optional

__all__ = [
    "SYMBOL_ALIASES",
    "DELISTED_SYMBOLS",
    "canonical_symbol",
    "normalize_symbol",
    "normalize_symbols",
    "is_delisted",
    "filter_delisted",
    "asset_class",
]

_DIR = os.path.dirname(os.path.abspath(__file__))
_ALIASES_PATH = os.path.join(_DIR, "symbol_aliases.json")
_DELISTED_PATH = os.path.join(_DIR, "delisted_symbols.json")

# ISO-4217 codes that can appear on either side of a Yahoo FX pair (=X).
_FIAT = frozenset(
    "USD EUR GBP JPY AUD CAD CHF NZD CNH MXN ZAR SEK NOK DKK SGD HKD TRY INR "
    "BRL PLN CZK HUF ILS KRW TWD THB MYR IDR PHP AED SAR RUB".split()
)

# Pair notations whose base is a coin, not an FX pair.
_QUOTE_SUFFIXES = ("USDT", "USDC", "BUSD", "USD")


def _load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


SYMBOL_ALIASES: dict[str, str] = {
    str(k).strip().upper(): str(v).strip()
    for k, v in _load_json(_ALIASES_PATH).get("aliases", {}).items()
}

DELISTED_SYMBOLS: dict[str, str] = {
    str(k).strip().upper(): str(v)
    for k, v in _load_json(_DELISTED_PATH).get("symbols", {}).items()
}

_PAIR_RE = re.compile(r"^([A-Z0-9]{2,12})[-/]?(USDT|USDC|BUSD|USD)$")


def _clean(symbol) -> str:
    return str(symbol or "").strip().upper().replace(" ", "")


def canonical_symbol(symbol: str) -> str:
    """Resolve aliases and notation without judging whether the result is fetchable.

    Returns "" for empty input. Never returns None — callers that must not fetch
    a dead symbol should use :func:`normalize_symbol`.
    """
    s = _clean(symbol)
    if not s:
        return ""

    # 1. Explicit, verified alias (rename, metal, index, coin-id artefact).
    if s in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[s]

    # 2. Already a complete Yahoo ticker — hand it back verbatim.
    if s.startswith("^") or s.endswith("=F") or s.endswith("=X"):
        return s

    # 3. A futures/forex ticker that picked up a crypto suffix (ZW=F-USD).
    if s.endswith("-USD") and ("=F" in s or "=X" in s):
        return s[: -len("-USD")]

    # 4. FX pair expressed as a crypto-looking symbol (EURUSD, EUR/USD, EURUSD=X).
    m = _PAIR_RE.match(s)
    if m:
        base, quote = m.group(1), m.group(2)
        if len(base) == 3 and base in _FIAT and quote in _FIAT:
            return f"{base}{quote}=X"
        # 5. Crypto pair notation -> <BASE>-USD, honouring known aliases.
        yf_sym = f"{base}-USD"
        return SYMBOL_ALIASES.get(yf_sym, yf_sym)

    # 6. Bare FX pair (no separator at all).
    if len(s) == 6 and s[:3] in _FIAT and s[3:] in _FIAT:
        return f"{s}=X"

    return s


def normalize_symbol(symbol: str) -> Optional[str]:
    """Return the Yahoo ticker for ``symbol``, or None if it can never resolve.

    None means "do not make the request": the symbol is on the committed
    delisted/unsupported list, so every fetch is a guaranteed 404.
    """
    s = canonical_symbol(symbol)
    if not s or s in DELISTED_SYMBOLS:
        return None
    return s


def normalize_symbols(symbols: Iterable[str]) -> dict[str, Optional[str]]:
    """Map each input symbol to its Yahoo ticker (or None). Order-preserving."""
    out: dict[str, Optional[str]] = {}
    for sym in symbols:
        out.setdefault(str(sym), normalize_symbol(sym))
    return out


def is_delisted(symbol: str) -> bool:
    """True when the symbol is known-unresolvable on Yahoo (after aliasing).

    Case-insensitive. `POPCAT1-USD` is True because its alias `POPCAT-USD` is
    itself unsupported — the whole chain is worthless to fetch.
    """
    s = canonical_symbol(symbol)
    return bool(s) and s in DELISTED_SYMBOLS


def filter_delisted(symbols: Iterable[str]) -> list:
    """Drop known-dead symbols before they reach a universe/fetch call.

    Order-preserving, and safe for list/tuple/set/generator input.
    """
    return [s for s in symbols if not is_delisted(s)]


def asset_class(symbol: str) -> str:
    """Classify a symbol as 'crypto' | 'forex' | 'futures' | 'index' | 'equity'.

    Used to route a symbol out of the crypto tracker when it is really an
    equity quoted with a `-USD` suffix (the SNDL case).
    """
    s = canonical_symbol(symbol)
    if not s:
        return "unknown"
    if s.startswith("^"):
        return "index"
    if s.endswith("=X"):
        return "forex"
    if s.endswith("=F"):
        return "futures"
    if s.endswith("-USD"):
        return "crypto"
    if len(s) == 6 and s[:3] in _FIAT and s[3:] in _FIAT:
        return "forex"
    return "equity"
