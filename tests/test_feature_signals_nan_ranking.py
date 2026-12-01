"""A NaN must never enter a feature-signal ranking.

The 2026-12-01 audit-CI break was a bare ``NaN`` token in the JSON, but the real
damage was silent: ``NaN <= 0`` is False, so the ``if price <= 0: return None``
guards let NaN through, ``_z_score`` then returned all-NaN (mu and sd both NaN),
and ``composites.sort(key=lambda x: -x[1])`` ordered NaN arbitrarily. A ticker
with a broken price series could win the rotation.

These tests pin the fix at both ends: the extractors reject non-finite inputs,
and a NaN that somehow survives is dropped before the sort.
"""
from __future__ import annotations

import math
import sys
import types
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.feature_signals import (  # noqa: E402
    bond_duration_momentum,
    commodity_term_cot,
    equity_momentum_quality,
    forex_carry_momentum,
)

MOMENTUM_MODULES = [
    bond_duration_momentum,
    equity_momentum_quality,
    forex_carry_momentum,
]


def _series(last_252, last_21, n=260, fill=100.0):
    vals = [fill] * n
    vals[-252] = last_252
    vals[-21] = last_21
    return pd.Series(vals)


@pytest.mark.parametrize("mod", MOMENTUM_MODULES)
def test_momentum_rejects_nan_prices(mod):
    assert mod._momentum_12_1(_series(float("nan"), 110.0)) is None
    assert mod._momentum_12_1(_series(100.0, float("nan"))) is None
    # A clean series still works, so the guard did not disable the signal.
    assert mod._momentum_12_1(_series(100.0, 110.0)) == pytest.approx(0.10)


@pytest.mark.parametrize("mod", MOMENTUM_MODULES)
def test_finite_helper(mod):
    assert mod._finite("2.5") == 2.5
    assert mod._finite(float("nan")) is None
    assert mod._finite(float("inf")) is None
    assert mod._finite(None) is None
    assert mod._finite("nope") is None


def test_equity_quality_score_rejects_nan_field():
    q = equity_momentum_quality._quality_score
    assert q({"returnOnEquity": float("nan"), "grossMargins": 0.4,
              "debtToEquity": 50, "revenueGrowth": 0.1}) is None
    assert q({"returnOnEquity": 0.2, "grossMargins": 0.4,
              "debtToEquity": 50, "revenueGrowth": 0.1}) is not None


def test_forex_realized_vol_rejects_nan():
    vals = [100.0] * 40
    vals[-1] = float("nan")  # NaN in the numerator poisons mu and sd
    assert forex_carry_momentum._realized_vol_annualized(pd.Series(vals)) is None
    assert forex_carry_momentum._realized_vol_annualized(pd.Series([100.0] * 40)) is not None


def test_commodity_term_spread_rejects_nan_leg(monkeypatch):
    monkeypatch.setattr(commodity_term_cot, "_download_latest",
                        lambda tick: float("nan"))
    assert commodity_term_cot.fetch_term_spread("CL=F") is None

    prices = {"CL=F": 80.0}
    monkeypatch.setattr(commodity_term_cot, "_download_latest",
                        lambda tick: prices.get(tick, 84.0))
    ts = commodity_term_cot.fetch_term_spread("CL=F")
    assert ts is not None and math.isfinite(ts["spread_pct"])


def _frame(last_252, last_21):
    vals = [100.0] * 260
    vals[-252] = last_252
    vals[-21] = last_21
    return pd.DataFrame({"Close": vals})


def test_bond_scan_excludes_nan_symbol_from_ranking(monkeypatch):
    """The regression: a NaN ticker must not be ranked, let alone win."""
    frames = {
        "BAD": _frame(float("nan"), float("nan")),  # broken series
        "S": _frame(100.0, 130.0),                  # best momentum + best carry
        "M": _frame(100.0, 110.0),
        "W": _frame(100.0, 102.0),
    }
    carries = {"S": 0.030, "M": 0.020, "W": 0.010}

    class _Ticker:
        def __init__(self, sym):
            self.sym = sym

        def history(self, **_kw):
            return frames[self.sym]

        @property
        def info(self):
            return {"yield": carries[self.sym]} if self.sym in carries else {}

    monkeypatch.setitem(sys.modules, "yfinance",
                        types.SimpleNamespace(Ticker=_Ticker))

    out = bond_duration_momentum.scan(universe=["BAD", "S", "M", "W"])

    symbols = [p["symbol"] for p in out["picks"]]
    assert "BAD" not in symbols, "a NaN price series entered the ranking"
    assert symbols[0] == "S"
    for pick in out["picks"]:
        for key in ("composite_z", "momentum_z", "percentile"):
            assert math.isfinite(pick[key]), f"{key} is non-finite"
