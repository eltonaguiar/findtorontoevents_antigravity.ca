"""One net bet per instrument per cycle (H-282), offline."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

from hourly_multi_edge_lab import collapse_candidates  # noqa: E402


def cand(symbol, family, score, klass="EQUITY", entry=100.0, atr=1.0):
    return {"asset_class": klass, "symbol": symbol, "family": family,
            "score": score, "entry": entry, "atr": atr, "detail": {"f": family}}


def test_opposite_arms_collapse_to_one_net_bet():
    bets = collapse_candidates([cand("NVDA", "technical", -0.44),
                                cand("NVDA", "fundamental", 1.0)])
    assert len(bets) == 1
    b = bets[0]
    assert b["symbol"] == "NVDA"
    assert b["arms"] == 2 and b["agreeing_arms"] == 1
    assert b["side"] == "LONG"          # mean +0.28
    assert abs(b["score"] - 0.28) < 1e-9
    assert b["family"] == "fundamental"  # largest |score| is the primary arm
    assert b["families"] == ["fundamental", "technical"]


def test_perfectly_cancelling_arms_produce_no_position():
    # +0.5 and -0.5 net to zero: no position, so no round trip to pay for.
    assert collapse_candidates([cand("MSFT", "pattern", 0.5),
                                cand("MSFT", "technical", -0.5)]) == []


def test_same_side_arms_merge_and_all_agree():
    bets = collapse_candidates([cand("MSFT", "pattern", 1.0),
                                cand("MSFT", "analyst", 1.0),
                                cand("MSFT", "fundamental", 1.0)])
    assert len(bets) == 1
    assert bets[0]["arms"] == 3 and bets[0]["agreeing_arms"] == 3
    assert bets[0]["side"] == "LONG" and bets[0]["score"] == 1.0


def test_distinct_symbols_stay_separate():
    bets = collapse_candidates([cand("AAPL", "pattern", 1.0),
                                cand("JPM", "analyst", 1.0)])
    assert {b["symbol"] for b in bets} == {"AAPL", "JPM"}


def test_same_symbol_different_classes_are_not_pooled():
    bets = collapse_candidates([cand("BTCUSDT", "pattern", 1.0, klass="CRYPTO"),
                                cand("BTCUSDT", "technical", -1.0, klass="FOREX")])
    assert len(bets) == 2


def test_net_short_when_the_majority_score_is_negative():
    bets = collapse_candidates([cand("UNH", "technical", -0.9),
                                cand("UNH", "analyst", -0.1)])
    assert bets[0]["side"] == "SHORT"
    assert abs(bets[0]["score"] + 0.5) < 1e-9


def test_collapse_is_empty_safe():
    assert collapse_candidates([]) == []
