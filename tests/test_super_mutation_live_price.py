"""Pins the live-price gate in genome.mutation_lab.super_mutations.

The super mutation strategies scan history from bar 55 and `break` at the first bar
whose conditions hold, then `_base_signal()` stamps `datetime.now()`. Before the gate,
a signal that fired 215 bars (5 weeks) ago shipped as today's entry at 63 % above
market — four such rows were in genome/data/mutation_lab_picks.json on 2026-12-11.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from genome.mutation_lab.super_mutations import (  # noqa: E402
    LIVE_PRICE_TOLERANCE,
    _fired_on_latest_bar,
    run_all_super_mutations,
)


def sig(price):
    return {"symbol": "BTCUSDT", "entry_price": price, "direction": "LONG"}


def test_signal_at_latest_close_is_kept():
    assert _fired_on_latest_bar(sig(46744.02), 46744.02) is True


def test_rounding_inside_tolerance_is_kept():
    # _base_signal rounds to 8 dp; a real latest-bar signal never drifts far.
    assert _fired_on_latest_bar(sig(46740.00), 46744.02) is True


@pytest.mark.parametrize("entry,close", [
    (76368.25, 46744.02),
    (2273.41, 1450.83),
    (90.22, 57.43),
])
def test_the_three_regime_filtered_rows_are_rejected(entry, close):
    # Real rows from the 2026-12-11 ledger: 56-63 % above the bar they claimed.
    assert _fired_on_latest_bar(sig(entry), close) is False


def test_the_mildly_stale_row_is_rejected():
    # drawdown_keltner_recovery SOLUSDT: 60.71 against a 57.43 close (5.7 %), 13 bars back.
    assert _fired_on_latest_bar(sig(60.71), 57.43) is False


@pytest.mark.parametrize("bad", [None, "n/a", 0, -1.0])
def test_missing_or_nonpositive_entry_is_rejected(bad):
    assert _fired_on_latest_bar(sig(bad), 57.43) is False


@pytest.mark.parametrize("last", [0.0, None, -5.0])
def test_unknown_last_close_fails_closed(last):
    assert _fired_on_latest_bar(sig(57.43), last) is False


def test_tolerance_is_the_documented_one():
    assert LIVE_PRICE_TOLERANCE == 0.01


def _df(close):
    n = 100
    return pd.DataFrame(
        {
            "Open": [close] * n,
            "High": [close * 1.01] * n,
            "Low": [close * 0.99] * n,
            "Close": [close] * n,
            "Volume": [1.0] * n,
        }
    )


def test_collector_drops_stale_and_keeps_live(monkeypatch):
    """run_all_super_mutations is the one place all 8 strategies pass through."""
    import genome.mutation_lab.super_mutations as sm

    monkeypatch.setattr(
        sm,
        "SUPER_MUTATION_STRATEGIES",
        {
            "fresh": {"fn": lambda df, s, c: [sig(float(df["Close"].iloc[-1]))]},
            "stale": {"fn": lambda df, s, c: [sig(90.22)]},
            "explodes": {"fn": lambda df, s, c: (_ for _ in ()).throw(RuntimeError("boom"))},
        },
    )

    out = sm.run_all_super_mutations(_df(57.43), "BTCUSDT")

    assert len(out) == 1
    assert out[0]["entry_price"] == pytest.approx(57.43)
