"""Tests for shared.symbol_hygiene — the yfinance 404 class.

Every expectation here is backed by a measured Yahoo chart response recorded in
symbol_aliases.json / delisted_symbols.json, or by the defect the normaliser
was written for (see the task: ~100 findings/48h of `Quote not found`).
"""

import json
from pathlib import Path

import pytest

from shared.symbol_hygiene import (
    DELISTED_SYMBOLS,
    SYMBOL_ALIASES,
    asset_class,
    canonical_symbol,
    filter_delisted,
    is_delisted,
    normalize_symbol,
    normalize_symbols,
)

SHARED = Path(__file__).resolve().parent.parent / "shared"


# ── 1. complete tickers pass through untouched ────────────────────────────
@pytest.mark.parametrize(
    "sym",
    ["GC=F", "ZW=F", "EURUSD=X", "^GDAXI", "^VIX", "BTC-USD", "SPY", "BRK-B"],
)
def test_complete_tickers_pass_through(sym):
    assert normalize_symbol(sym) == sym


# ── 2. metals and index aliases ────────────────────────────────────────────
@pytest.mark.parametrize(
    "raw,want",
    [
        ("XAUUSD", "GC=F"),
        ("xauusd", "GC=F"),
        ("XAGUSD", "SI=F"),
        ("XPTUSD", "PL=F"),
        ("XPDUSD", "PA=F"),
        ("FDAX", "^GDAXI"),
        ("FDAX=F", "^GDAXI"),
        ("DAX", "^GDAXI"),
    ],
)
def test_metals_and_index_aliases(raw, want):
    assert normalize_symbol(raw) == want


def test_metal_is_not_sent_to_yahoo_as_xauusd():
    # Measured 2026-12-08: XAUUSD and XAUUSD=X both return HTTP 404.
    assert canonical_symbol("XAUUSD") != "XAUUSD=X"


# ── 3. coin-id artefact suffix ─────────────────────────────────────────────
def test_coin_id_artefact_suffix_is_dropped():
    assert canonical_symbol("POPCAT1-USD") == "POPCAT-USD"
    assert canonical_symbol("HIFI1-USD") == "HIFI-USD"
    assert canonical_symbol("IMX1-USD") == "IMX-USD"
    assert canonical_symbol("MEW1-USD") == "MEW-USD"
    assert canonical_symbol("ZRO1-USD") == "ZRO-USD"


def test_artefact_symbol_that_resolves_on_yahoo_is_fixed():
    # SUI only resolves as SUI20947-USD; SUI-USD 404s.
    assert normalize_symbol("SUI-USD") == "SUI20947-USD"
    assert normalize_symbol("PEPE-USD") == "PEPE24478-USD"
    assert normalize_symbol("HYPE-USD") == "HYPE32196-USD"
    assert normalize_symbol("RNDR-USD") == "RENDER-USD"


# ── 4. delisted / unsupported: never fetched ───────────────────────────────
@pytest.mark.parametrize("sym", ["NKLA", "nkla", "MULN", "VERB", "WDRW", "POPCAT-USD"])
def test_dead_symbols_resolve_to_none(sym):
    assert normalize_symbol(sym) is None
    assert is_delisted(sym)


def test_artefact_of_dead_coin_is_also_dead():
    # alias chain POPCAT1-USD -> POPCAT-USD -> unsupported
    assert normalize_symbol("POPCAT1-USD") is None
    assert is_delisted("POPCAT1-USD")


def test_live_tickers_are_not_flagged():
    # WKHS / BBIG / ESSC / SNDL all returned 200 from the Yahoo chart endpoint
    # on 2026-12-08 even though an older hand-maintained list blocked them.
    for sym in ("WKHS", "BBIG", "ESSC", "SNDL", "SNDL-USD", "AAPL", "GME", "UVXY"):
        assert not is_delisted(sym), f"{sym} resolves on Yahoo; must not be filtered"
        assert normalize_symbol(sym)


def test_filter_delisted_removes_dead_preserves_order():
    seed = ["AAPL", "NKLA", "MSFT", "MULN", "POPCAT1-USD", "GME"]
    assert filter_delisted(seed) == ["AAPL", "MSFT", "GME"]


def test_filter_delisted_empty_and_noop():
    assert filter_delisted([]) == []
    assert filter_delisted(("AAPL", "MSFT")) == ["AAPL", "MSFT"]


# ── 5. equities routed out of the crypto tracker ───────────────────────────
def test_sndl_usd_is_an_equity_not_a_crypto_pair():
    assert asset_class("SNDL-USD") == "equity"
    assert normalize_symbol("SNDL-USD") == "SNDL"
    assert asset_class("BTC-USD") == "crypto"
    assert asset_class("BTCUSDT") == "crypto"
    assert normalize_symbol("BTCUSDT") == "BTC-USD"
    assert normalize_symbol("BTC/USDT") == "BTC-USD"


# ── 6. ticker-format defects from the findings table ───────────────────────
def test_futures_ticker_never_gets_usd_suffix():
    assert normalize_symbol("ZW=F-USD") == "ZW=F"
    assert normalize_symbol("GC=F-USD") == "GC=F"


def test_renamed_ticker_alias():
    assert normalize_symbol("SQ") == "XYZ"


def test_fx_pairs_resolve_to_yahoo_form():
    assert normalize_symbol("EURUSD") == "EURUSD=X"
    assert normalize_symbol("EUR/USD") == "EURUSD=X"
    assert normalize_symbol("EURUSD=X") == "EURUSD=X"
    assert asset_class("EURUSD") == "forex"


def test_asset_class_buckets():
    assert asset_class("GC=F") == "futures"
    assert asset_class("^GDAXI") == "index"
    assert asset_class("AAPL") == "equity"
    assert asset_class("") == "unknown"


# ── 7. committed data files stay parseable and internally consistent ───────
def test_alias_targets_are_resolvable_except_documented_dead_coins():
    # Aliases exist to turn a notation into a real ticker. A handful of coin-id
    # aliases (POPCAT1-USD -> POPCAT-USD) strip the artefact suffix and then land
    # on a symbol Yahoo still does not carry; those chains must end in the dead
    # list, and they are the ONLY ones allowed to.
    dead_targets = {dst for dst in SYMBOL_ALIASES.values() if dst in DELISTED_SYMBOLS}
    assert dead_targets == {
        "POPCAT-USD", "HIFI-USD", "IMX-USD", "MEW-USD", "ZRO-USD",
        "COMP-USD", "ROBO-USD", "THE-USD",
    }


def test_json_files_are_valid_and_meta_documented():
    for name in ("symbol_aliases.json", "delisted_symbols.json"):
        doc = json.loads((SHARED / name).read_text(encoding="utf-8"))
        assert doc["_meta"]["verified"]
    aliases = json.loads((SHARED / "symbol_aliases.json").read_text(encoding="utf-8"))
    dead = json.loads((SHARED / "delisted_symbols.json").read_text(encoding="utf-8"))
    # every dead entry carries a reason
    assert all(reason for reason in dead["symbols"].values())
    # no symbol is both an alias source and a delisted entry
    assert not set(aliases["aliases"]) & set(dead["symbols"])


def test_normalize_symbols_maps_originals_to_targets():
    out = normalize_symbols(["NKLA", "XAUUSD", "BTC-USD"])
    assert out == {"NKLA": None, "XAUUSD": "GC=F", "BTC-USD": "BTC-USD"}


# ── 8. no source file pins yfinance to a ticker we measured as dead ────────
def test_no_yf_ticker_override_points_at_a_dead_symbol():
    """`"yf_ticker": "..."` overrides are how `alpha_engine/config.py` pinned
    yfinance to POPCAT1-USD / HIFI1-USD / IMX1-USD — the exact symbols behind
    the alpha-engine-fast findings. Any such override must resolve."""
    import re

    repo = Path(__file__).resolve().parent.parent
    pattern = re.compile(r'"yf_ticker"\s*:\s*"([^"]+)"')
    offenders = []
    for path in repo.rglob("*.py"):
        if "site-packages" in str(path) or path.parts[-2:] == ("tests",) or "/tests/" in str(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in pattern.finditer(text):
            target = match.group(1)
            if normalize_symbol(target) is None:
                offenders.append(f"{path.relative_to(repo)}: yf_ticker={target}")
    assert not offenders, "yf_ticker overrides point at dead symbols: " + "; ".join(offenders)

