#!/usr/bin/env python3
"""Tests for the H-201 spread/beta verdict tool.

The Newey-West regression is the statistic the verdict turns on. If its standard
errors are wrong the alpha CI is wrong and the GO/NO-GO is wrong, silently.
Deterministic, offline.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
for p in (str(REPO), str(REPO / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

from tools.research.h201_spread_beta import (  # noqa: E402
    dsr,
    expected_max_sr,
    newey_west,
    turnover_per_rebalance,
)


def _ols_se(y: np.ndarray, x: np.ndarray) -> float:
    """Plain iid OLS standard error of the intercept, for comparison."""
    n = len(y)
    X = np.column_stack([np.ones(n), x])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    e = y - X @ beta
    s2 = float(e @ e) / (n - 2)
    return float(np.sqrt(s2 * np.linalg.inv(X.T @ X)[0, 0]))


def _ar1_noise(n: int, phi: float, sd: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    e = np.zeros(n)
    for i in range(1, n):
        e[i] = phi * e[i - 1] + rng.normal(0.0, sd)
    return e


def test_recovers_the_true_beta():
    rng = np.random.default_rng(1)
    n = 2000
    x = rng.normal(0.0, 0.01, n)
    y = 0.0005 + 1.3 * x + rng.normal(0.0, 0.002, n)
    r = newey_west(y, x)
    assert r["beta"] == pytest.approx(1.3, abs=0.05)
    assert r["alpha_bps"] == pytest.approx(5.0, abs=2.0)


def test_alpha_ci_covers_zero_for_pure_beta():
    """y is beta*x plus noise: alpha must not be called significant."""
    rng = np.random.default_rng(2)
    n = 1500
    x = rng.normal(0.0, 0.01, n)
    y = 1.0 * x + rng.normal(0.0, 0.004, n)
    r = newey_west(y, x)
    lo, hi = r["alpha_ci95_bps"]
    assert lo < 0.0 < hi, f"alpha CI {lo, hi} excluded zero for a pure-beta series"


def test_hac_widens_the_standard_error_under_autocorrelation():
    """The whole point of Newey-West: iid SE understates an autocorrelated error.

    A 21-day rebalance on a 126-day signal makes the residual serially
    correlated; using the iid SE would overstate alpha's significance.
    """
    rng = np.random.default_rng(3)
    n = 3000
    x = rng.normal(0.0, 0.01, n)
    y = 0.0 + 1.0 * x + _ar1_noise(n, phi=0.8, sd=0.004, seed=4)
    r = newey_west(y, x, lag=21)
    iid = _ols_se(y, x)
    assert r["alpha_se_bps"] > 1.5 * iid * 1e4, (
        f"HAC SE {r['alpha_se_bps']:.3f}bp not materially above iid "
        f"{iid * 1e4:.3f}bp -- the estimator is not correcting")


def test_hac_matches_ols_when_the_error_is_white():
    """With no serial correlation the correction must be approximately neutral."""
    rng = np.random.default_rng(5)
    n = 4000
    x = rng.normal(0.0, 0.01, n)
    y = 1.0 * x + rng.normal(0.0, 0.004, n)
    r = newey_west(y, x, lag=21)
    iid = _ols_se(y, x) * 1e4
    assert r["alpha_se_bps"] == pytest.approx(iid, rel=0.25)


def test_r2_is_bounded_and_zero_for_noise():
    rng = np.random.default_rng(6)
    n = 2000
    x = rng.normal(0.0, 0.01, n)
    y = rng.normal(0.0, 0.01, n)      # independent of x
    r = newey_west(y, x)
    assert r["r2"] < 0.01
    y2 = 1.0 * x + rng.normal(0.0, 0.001, n)
    assert 0.0 <= newey_west(y2, x)["r2"] <= 1.0


def test_expected_max_sharpe_rises_with_trials():
    var_sr = 0.0012
    vals = [expected_max_sr(n, var_sr) for n in (2, 29, 120, 1000)]
    assert vals == sorted(vals), vals
    assert vals[0] > 0.0


def test_dsr_falls_as_the_bar_rises():
    rng = np.random.default_rng(7)
    x = rng.normal(0.0006, 0.008, 1500)   # sr ~ 0.075
    low_bar = dsr(x, 0.03)
    high_bar = dsr(x, 0.09)
    assert 0.0 <= high_bar < low_bar <= 1.0


def test_turnover_counts_rebalances_by_movement_not_by_stride():
    """Regression: slicing iloc[::21] missed the rebalance rows and returned nan."""
    import pandas as pd
    idx = pd.bdate_range("2020-01-01", periods=120)
    cols = ["A", "B", "C", "D"]
    w = pd.DataFrame(0.0, index=idx, columns=cols)
    # rebalance on rows 0, 30, 60, 90: a full swap each time
    for r, (long_, short_) in zip((0, 30, 60, 90), (("A", "B"), ("C", "D"), ("A", "C"), ("B", "D"))):
        w.iloc[r:, :] = 0.0
        w.iloc[r:, w.columns.get_loc(long_)] = 0.5
        w.iloc[r:, w.columns.get_loc(short_)] = 0.5
    t = turnover_per_rebalance(w)
    # 4 rebalances, not 3: the opening position counts (row 0's lag was NaN).
    assert t["n_rebalances"] == 4, t
    # sum|dw| is 1.0 to open the book, 2.0 for a complete swap, 1.0 for a
    # single-name change, 2.0 for another swap -> mean 1.5. A full replacement
    # scoring 2.0 is why the field is not called "one-way turnover".
    assert t["mean_abs_weight_change"] == pytest.approx(1.5, abs=1e-9)
    assert np.isfinite(t["annual_cost_drag_bps"])
    assert t["annual_cost_drag_bps"] == pytest.approx(1.5 * 10 * 12.0, rel=1e-9)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
