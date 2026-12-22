"""Offline tests for tools/genome_ledger_price_integrity.py.

The two things worth pinning are the ones that were wrong in practice:

  * a ledger must be judged at its OWN bar interval — comparing a 1h snapshot to
    a 4h close made dna_winner_picks.json read PRICES_NOT_MARKET on ~1.3 % of
    ordinary intra-bar drift;
  * the 99-bar offset signature must be a *systematic* majority, not a
    coincidence in a handful of rows.

No network: only the pure functions are exercised.
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.genome_ledger_price_integrity import (  # noqa: E402
    DEFAULT_INTERVAL,
    MIN_ROWS_FOR_VERDICT,
    _verdict,
    ledger_interval,
    price_matches_bar,
    rows_of,
)


def test_ledger_interval_reads_metadata():
    assert ledger_interval({"metadata": {"interval": "1h"}, "picks": []}) == "1h"
    assert ledger_interval({"metadata": {"interval": "4h"}, "picks": []}) == "4h"


def test_ledger_interval_defaults_when_absent_or_unknown():
    assert ledger_interval({"picks": []}) == DEFAULT_INTERVAL
    assert ledger_interval({"metadata": {}, "picks": []}) == DEFAULT_INTERVAL
    assert ledger_interval({"metadata": {"interval": "7m"}, "picks": []}) == DEFAULT_INTERVAL
    assert ledger_interval({"metadata": {"interval": None}}) == DEFAULT_INTERVAL
    # A bare list has no metadata to read.
    assert ledger_interval([{"symbol": "BTCUSDT"}]) == DEFAULT_INTERVAL


def test_rows_of_supports_bare_list_and_wrapper():
    rows = [{"symbol": "BTCUSDT", "entry_price": 1.0}]
    assert rows_of(rows) == rows
    assert rows_of({"picks": rows}) == rows
    assert rows_of({"closed_picks": rows}) == rows
    assert rows_of({"metadata": {}}) == []


def test_verdict_needs_enough_rows():
    # One row 50 % off the market is not evidence of a fabrication.
    assert MIN_ROWS_FOR_VERDICT == 10
    assert _verdict([False] * 9, [0] * 9) == "TOO_FEW_ROWS"


def test_verdict_ok_when_almost_all_match():
    assert _verdict([True] * 20, [0] * 20) == "OK"


def test_verdict_detects_the_99_bar_signature():
    # 40 % of rows sitting exactly 99 bars back is the reversed-provider fingerprint.
    offsets = [99] * 8 + [1] * 12
    assert _verdict([False] * 20, offsets) == "STALE_99_BARS"


def test_verdict_ignores_a_stray_99_bar_row():
    # 1 in 20 is a coincidence, not a reversed series.
    offsets = [99] + [0] * 19
    assert _verdict([False] * 20, offsets) == "PRICES_NOT_MARKET"


def test_verdict_flags_far_off_prices_without_the_signature():
    assert _verdict([False] * 20, [5] * 20) == "PRICES_NOT_MARKET"


def test_price_matches_bar_accepts_close_or_intra_bar_range():
    # Bar-aligned ledger: price equals the close.
    bar = {"close": 100.0, "low": 90.0, "high": 110.0}
    assert price_matches_bar(100.5, bar)
    # Live-priced ledger: spot price recorded at 12:34 is inside the bar's
    # [low, high] even though it is 5 % away from the bar close (which includes
    # price action after 12:34).
    assert price_matches_bar(105.0, bar)
    assert price_matches_bar(91.0, bar)
    # 1 % tolerance on both the close and the range edges.
    assert price_matches_bar(110.5, bar)
    assert price_matches_bar(89.5, bar)


def test_price_matches_bar_rejects_prices_outside_the_market():
    bar = {"close": 100.0, "low": 90.0, "high": 110.0}
    # A stale price from 99 bars back is outside this bar's range.
    assert not price_matches_bar(150.0, bar)
    assert not price_matches_bar(70.0, bar)
    # Missing range data falls back to the close check only.
    assert price_matches_bar(100.2, {"close": 100.0})
    assert not price_matches_bar(105.0, {"close": 100.0})
