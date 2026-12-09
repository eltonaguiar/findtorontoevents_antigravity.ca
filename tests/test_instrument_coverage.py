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
                 "rows_unknown": 0, "unknown_by_row": {},
                 "definition": c["definition"]}, c


def test_named_wins_over_legs():
    """A fill that carries both its own symbol and legs is NAMED, not a pair."""
    rows = [_row("R", [{"symbol": "SPY", "symbol_legs": "SPY|QQQ"}])]
    c = H.instrument_coverage(rows)
    assert c["named"] == 1 and c["pair_legs"] == 0, c
