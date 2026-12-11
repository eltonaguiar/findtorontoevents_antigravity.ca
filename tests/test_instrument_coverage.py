"""instrument_coverage: three states, counts only, no statistic reads it."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "tools"))

import strategy_hub as H  # noqa: E402


def _row(rid, trades):
    return {"id": rid, "evidence": {"trades": trades}}


def test_named_pair_unknown_are_counted_separately():
    rows = [
        _row("R-NAMED", [{"symbol": "SPY", "net_pct": 1.0},
                         {"symbol": "TLT", "net_pct": -0.5}]),
        _row("R-PAIR", [{"symbol_legs": "XRP-USD|DOGE-USD", "net_pct": 2.0}]),
        _row("R-LEGS", [{"legs": [{"symbol": "HG=F"}, {"symbol": "GC=F"}]}]),
        _row("R-UNKNOWN", [{"net_pct": 0.1}, {"net_pct": 0.2}]),
    ]
    c = H.instrument_coverage(rows)
    assert c["fills_total"] == 6, c
    assert c["named"] == 2, c
    assert c["pair_legs"] == 2, c
    assert c["unknown"] == 2, c
    assert c["unknown_row_declared"] == 0 and c["unknown_row_undeclared"] == 2, c
    assert c["rows_unknown"] == 1, c
    assert c["unknown_by_row"] == {"R-UNKNOWN": 2}, c
    assert c["named"] + c["pair_legs"] + c["unknown"] == c["fills_total"]


def test_blank_symbol_with_whitespace_is_not_named():
    rows = [_row("R", [{"symbol": "   ", "symbol_legs": "TLT|IEF"}])]
    c = H.instrument_coverage(rows)
    assert c["named"] == 0 and c["pair_legs"] == 1, c


def test_empty_and_malformed_ledgers_do_not_raise():
    rows = [_row("A", []), {"id": "B"}, {"id": "C", "evidence": {"trades": [None, 3]}}]
    c = H.instrument_coverage(rows)
    assert c == {"fills_total": 0, "named": 0, "pair_legs": 0, "unknown": 0,
                 "unknown_row_declared": 0, "unknown_row_undeclared": 0,
                 "rows_unknown": 0, "unknown_by_row": {},
                 "unknown_row_declarations": {},
                 "definition": c["definition"]}, c


def test_named_wins_over_legs():
    """A fill that carries both its own symbol and legs is NAMED, not a pair."""
    rows = [_row("R", [{"symbol": "SPY", "symbol_legs": "SPY|QQQ"}])]
    c = H.instrument_coverage(rows)
    assert c["named"] == 1 and c["pair_legs"] == 0, c


def test_row_declaration_is_counted_not_converted_to_a_symbol():
    """A row may declare its instruments while its fills stamp none.

    Those fills stay `unknown` for price testing - a declaration is not a fill
    stamp - but the block separates them from fills no part of the row explains.
    """
    rows = [
        {"id": "R-DECLARED", "data_source": "yfinance daily OHLC (TLT, HYG, IEF)",
         "evidence": {"trades": [{"net_pct": 0.1}, {"net_pct": -0.2}]}},
        {"id": "R-SILENT", "evidence": {"trades": [{"net_pct": 0.3}]}},
        {"id": "R-NAMED", "data_source": "SPY",
         "evidence": {"trades": [{"symbol": "SPY", "net_pct": 0.4}]}},
    ]
    c = H.instrument_coverage(rows)
    assert c["unknown"] == 3, c
    assert c["unknown_row_declared"] == 2, c
    assert c["unknown_row_undeclared"] == 1, c
    assert c["unknown_row_declarations"] == {
        "R-DECLARED": {"text": "yfinance daily OHLC (TLT, HYG, IEF)",
                       "tickers": ["TLT", "HYG", "IEF"]}}, c
    # a named fill is never reclassified by its row's declaration
    assert c["named"] == 1, c
    assert c["named"] + c["pair_legs"] + c["unknown"] == c["fills_total"]


def test_evidence_level_declaration_and_list_form_are_read():
    rows = [
        {"id": "R-EV", "evidence": {"universe": ["SPY", "QQQ"],
                                    "trades": [{"net_pct": 0.1}]}},
        {"id": "R-BLANK", "data_source": "   ",
         "evidence": {"trades": [{"net_pct": 0.2}]}},
    ]
    c = H.instrument_coverage(rows)
    assert c["unknown"] == 2, c
    assert c["unknown_row_declared"] == 1, c
    assert c["unknown_row_declarations"] == {"R-EV": {"text": "SPY, QQQ",
                                                       "tickers": ["SPY", "QQQ"]}}, c


def test_a_pathlike_declaration_names_no_ticker_and_stays_undeclared():
    """"yfinance (cached data/cache/hub_scan, real exchange bars)" names no instrument.

    A declaration that only describes the cache must not be counted as an
    instrument claim; otherwise the block reports coverage the board does not have.
    """
    rows = [{"id": "HERMES-N08",
             "data_source": "yfinance (cached data/cache/hub_scan, real exchange bars)",
             "evidence": {"trades": [{"net_pct": 0.1}, {"net_pct": 0.2}]}}]
    c = H.instrument_coverage(rows)
    assert c["unknown"] == 2, c
    assert c["unknown_row_declared"] == 0, c
    assert c["unknown_row_undeclared"] == 2, c
    assert c["unknown_row_declarations"] == {}, c


def test_futures_suffix_and_caret_tickers_are_extracted():
    rows = [{"id": "R", "data_source": "yfinance HG=F & GC=F daily; ^VIX signal",
             "evidence": {"trades": [{"net_pct": 0.1}]}}]
    c = H.instrument_coverage(rows)
    assert c["unknown_row_declarations"]["R"]["tickers"] == ["HG=F", "GC=F", "^VIX"], c
