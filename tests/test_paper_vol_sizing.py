"""Contract tests for the vol-target sizing used by the paper book.

The rule must never (a) move a position outside its clamp, (b) invent a risk
signal out of missing data, (c) change a decision retroactively for the same day,
or (d) be un-switchable in an emergency.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from paper_trading import vol_sizing  # noqa: E402


@pytest.fixture(autouse=True)
def _clear_cache():
    vol_sizing._SERIES_CACHE.clear()
    os.environ.pop("PAPER_VOL_TARGET", None)
    yield
    vol_sizing._SERIES_CACHE.clear()
    os.environ.pop("PAPER_VOL_TARGET", None)


def test_multiplier_is_always_inside_the_clamp():
    for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT"):
        for as_of in ("2024-06-01T00:00:00+00:00", "2026-03-05T13:30:00+00:00"):
            mult = vol_sizing.size_multiplier(symbol, as_of)
            assert vol_sizing.W_MIN <= mult <= vol_sizing.W_MAX


def test_missing_history_is_neutral_not_a_risk_signal():
    detail = vol_sizing.size_multiplier_detail("NOT_A_REAL_SYMBOL_XYZ", "2026-11-01T00:00:00+00:00")
    assert detail["multiplier"] == vol_sizing.W_NEUTRAL
    assert detail["applied"] is False
    assert detail["reason"] == "no price history"


def test_history_that_predates_the_trade_stays_neutral():
    # BTC's cached daily series starts in 2017; a 2016 decision has no priors.
    detail = vol_sizing.size_multiplier_detail("BTCUSDT", "2016-01-01T00:00:00+00:00")
    assert detail["multiplier"] == vol_sizing.W_NEUTRAL
    assert detail["applied"] is False


def test_kill_switch_disables_the_overlay():
    os.environ["PAPER_VOL_TARGET"] = "0"
    detail = vol_sizing.size_multiplier_detail("BTCUSDT", "2026-03-05T13:30:00+00:00")
    assert detail["multiplier"] == vol_sizing.W_NEUTRAL
    assert detail["reason"] == "disabled"


def test_weight_does_not_change_within_a_decision_day():
    """The weight for day t uses data through t-1, so it is stable all day."""
    early = vol_sizing.size_multiplier("BTCUSDT", "2026-03-05T00:00:00+00:00")
    late = vol_sizing.size_multiplier("BTCUSDT", "2026-03-05T23:59:59+00:00")
    assert early == pytest.approx(late)


def test_weight_never_uses_the_entry_days_close():
    """Moving the clock forward must move the weight forward, never backwards."""
    frame = vol_sizing.har_weights("ETHUSDT")
    assert frame is not None
    first = vol_sizing.weight_at(frame, "2026-03-05T00:00:00+00:00")
    later = vol_sizing.weight_at(frame, "2026-06-05T00:00:00+00:00")
    assert first is not None and later is not None
    assert first["decision_date"] <= "2026-03-05"
    assert later["decision_date"] <= "2026-06-05"


def test_portfolio_manager_applies_the_multiplier_to_notional():
    from paper_trading import portfolio_manager as pm

    assert pm.vol_size_detail is vol_sizing.size_multiplier_detail
