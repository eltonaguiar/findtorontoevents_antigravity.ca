"""
Tests for the equity-scanner blocklist (ISSUE 3), now backed by the shared
symbol-hygiene source of truth.

`STOCKS/scanners/delisted_symbols` is a thin re-export of
`shared/symbol_hygiene`, so these assertions protect the scanner call sites:
a symbol on the list must never reach `yfinance.download()`.
"""

import sys
from pathlib import Path

SCANNERS = Path(__file__).resolve().parent.parent / "STOCKS" / "scanners"
if str(SCANNERS) not in sys.path:
    sys.path.insert(0, str(SCANNERS))

from delisted_symbols import DELISTED_SYMBOLS, filter_delisted, is_delisted

from shared.symbol_hygiene import normalize_symbol


def test_named_delisted_tickers_flagged():
    for sym in ("NKLA", "SURF", "FFIE", "MULN", "VERB", "WDRW"):
        assert is_delisted(sym), f"{sym} should be flagged delisted"
        assert sym in DELISTED_SYMBOLS


def test_renamed_ticker_is_aliased_not_delisted():
    # SQ stopped trading, but its data lives on as XYZ — dropping it would
    # throw away a fetchable symbol. It belongs in symbol_aliases.json.
    assert not is_delisted("SQ")
    assert normalize_symbol("SQ") == "XYZ"


def test_case_insensitive():
    assert is_delisted("nkla")
    assert is_delisted("  Surf ")


def test_live_tickers_not_flagged():
    # WKHS/BBIG/ESSC resolve on Yahoo (HTTP 200 on 2026-12-08) and were
    # wrongly blocked by the previous hand-maintained list.
    for sym in ("AAPL", "MSFT", "NVDA", "SPY", "GME", "AMC", "WKHS", "BBIG", "ESSC"):
        assert not is_delisted(sym), f"{sym} is live, must not be filtered"


def test_filter_removes_delisted_preserves_order():
    seed = ["AAPL", "NKLA", "MSFT", "MULN", "GME", "FFIE", "SURF"]
    out = filter_delisted(seed)
    assert out == ["AAPL", "MSFT", "GME"]


def test_filter_empty_and_noop():
    assert filter_delisted([]) == []
    assert filter_delisted(["AAPL", "MSFT"]) == ["AAPL", "MSFT"]


if __name__ == "__main__":
    test_named_delisted_tickers_flagged()
    test_renamed_ticker_is_aliased_not_delisted()
    test_case_insensitive()
    test_live_tickers_not_flagged()
    test_filter_removes_delisted_preserves_order()
    test_filter_empty_and_noop()
    print("OK — all delisted-symbol tests passed")
