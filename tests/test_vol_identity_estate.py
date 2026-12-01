#!/usr/bin/env python3
"""Tests for the vol-model identity instrument (tools/research/vol_identity_estate.py).

The instrument is the deliverable: if it silently breaks, every verdict in
research/VOL_IDENTITY_ESTATE_2026-12-01.md is wrong. These tests pin the
answers the instrument must give on inputs whose answers are known by
construction, and guard the causality of the forecast generators.

Deterministic, offline, no network.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parent.parent
for p in (str(REPO), str(REPO / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from tools.research.vol_identity_estate import (  # noqa: E402
    R2_FLOOR,
    joint_regression,
    m_har3,
    verdict_of,
)


def _regressors(n: int = 800, seed: int = 7):
    """Trailing and forward vol with realistic persistence and correlation."""
    rng = np.random.default_rng(seed)
    known = 12.0 + rng.gamma(2.0, 2.0, n)
    fwd = 0.6 * known + 0.4 * (12.0 + rng.gamma(2.0, 2.0, n))
    return known, fwd


# ---------------------------------------------------------------------------
# the instrument gives the right answer when the answer is known
# ---------------------------------------------------------------------------

def test_forecast_equal_to_known_scores_share_one():
    """fc = trailing vol is a pure nowcast: b_known = 1, b_fwd = 0."""
    known, fwd = _regressors()
    r = joint_regression(known.copy(), known, fwd)
    assert r["nowcast_share"] == pytest.approx(1.0, abs=1e-6)
    assert r["b_known"] == pytest.approx(1.0, abs=1e-6)
    assert r["b_fwd"] == pytest.approx(0.0, abs=1e-6)
    assert r["r2"] == pytest.approx(1.0, abs=1e-9)


def test_forecast_equal_to_forward_scores_share_zero():
    """fc = forward vol is clairvoyant: b_known = 0, b_fwd = 1."""
    known, fwd = _regressors()
    r = joint_regression(fwd.copy(), known, fwd)
    assert r["nowcast_share"] == pytest.approx(0.0, abs=1e-6)
    assert r["b_fwd"] == pytest.approx(1.0, abs=1e-6)


def test_half_and_half_scores_share_one_half():
    """A genuine 50/50 blend must read as MIXED, not as a nowcast."""
    known, fwd = _regressors()
    fc = 0.5 * known + 0.5 * fwd
    r = joint_regression(fc, known, fwd)
    assert r["nowcast_share"] == pytest.approx(0.5, abs=0.02)


def test_pure_noise_is_uninformative_not_a_verdict():
    """Noise must not be handed a share; the R2 floor has to catch it."""
    known, fwd = _regressors()
    rng = np.random.default_rng(11)
    fc = rng.normal(12.0, 3.0, len(known))
    r = joint_regression(fc, known, fwd)
    assert r["r2"] < R2_FLOOR
    assert verdict_of(r) == "UNINFORMATIVE"


def test_share_is_invariant_to_forecast_units():
    """A model reporting bps instead of percent must get the same verdict.

    This is the property that stops a units bug from laundering a nowcast.
    """
    known, fwd = _regressors()
    fc = 0.9 * known + 0.1 * fwd
    a = joint_regression(fc, known, fwd)
    b = joint_regression(fc * 100.0, known, fwd)   # same forecast, in bps
    assert a["nowcast_share"] == pytest.approx(b["nowcast_share"], abs=1e-9)
    assert a["r2"] == pytest.approx(b["r2"], abs=1e-9)


def test_exact_fit_suppresses_exploding_tstats():
    """On an exact fit the SEs are ~1e-17; t-stats must be withheld, not 1e16."""
    known, fwd = _regressors()
    r = joint_regression(known.copy(), known, fwd)
    assert r["exact_fit"] is True
    assert not np.isfinite(r["t_known"])


@pytest.mark.parametrize("share,expected", [
    (0.99, "NOWCAST"),
    (0.85, "NOWCAST"),
    (0.70, "MOSTLY_NOWCAST"),
    (0.50, "MIXED"),
    (0.10, "FORECAST"),
])
def test_verdict_bands(share, expected):
    row = {"nowcast_share": share, "r2": 0.5}
    assert verdict_of(row) == expected


def test_insufficient_rows_errors_rather_than_guessing():
    known, fwd = _regressors(n=20)
    r = joint_regression(known.copy(), known, fwd)
    assert "error" in r
    assert verdict_of(r) == "UNMEASURED"


# ---------------------------------------------------------------------------
# causality — the bug class that produced the retractions
# ---------------------------------------------------------------------------

def _synthetic_price(n: int = 900, seed: int = 3) -> pd.Series:
    rng = np.random.default_rng(seed)
    # vol-clustered random walk so rv20 is a meaningful series
    vol = 0.01 * (1.0 + 0.5 * np.abs(rng.normal(size=n)).cumsum() / np.sqrt(n))
    ret = rng.normal(0.0, 1.0, n) * vol
    px = 100.0 * np.exp(np.cumsum(ret))
    idx = pd.bdate_range("2010-01-01", periods=n)
    return pd.Series(px, index=idx)


def test_har3_does_not_read_the_future():
    """Scrambling prices AFTER bar 600 must not move any forecast BEFORE it.

    This is the test that catches positional misalignment: writing a forecast
    into out.iloc[i] when the source series was dropna'd hands the model ~19
    bars of look-ahead, and the model then looks clairvoyant (R2 ~ 1.0).
    """
    px = _synthetic_price()
    fc_before = m_har3(px, step=20)

    px2 = px.copy()
    px2.iloc[600:] = px2.iloc[600:] * 1.7      # scramble the future
    fc_after = m_har3(px2, step=20)

    checked = 0
    for ts in fc_before.index:
        if ts >= px.index[600]:
            continue
        a, b = fc_before.loc[ts], fc_after.loc[ts]
        if not np.isfinite(a):
            continue
        assert np.isfinite(b), f"forecast at {ts} vanished after future change"
        assert a == pytest.approx(b, rel=1e-9), (
            f"forecast at {ts} changed when only FUTURE prices changed "
            f"({a} -> {b}): the generator is reading ahead")
        checked += 1
    assert checked > 5, "causality test did not actually exercise any forecast"


def test_har3_changes_when_the_past_changes():
    """The complement: the forecast must depend on data at or before its bar.

    A generator that ignored the past would pass the causality test vacuously.
    """
    px = _synthetic_price()
    fc_before = m_har3(px, step=20)

    px2 = px.copy()
    px2.iloc[:400] = px2.iloc[:400] * 1.7      # change only the past
    fc_after = m_har3(px2, step=20)

    moved = 0
    for ts in fc_before.index:
        if ts < px.index[450]:
            continue
        a, b = fc_before.loc[ts], fc_after.loc[ts]
        if np.isfinite(a) and np.isfinite(b) and a != pytest.approx(b, rel=1e-6):
            moved += 1
    assert moved > 5, "forecasts ignored the past entirely"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
