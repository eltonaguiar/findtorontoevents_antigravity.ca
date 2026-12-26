"""Regression tests for the four pass/fail checks in statistical_validator.py.

Context (issue #2773): the daily workflow
"Statistical Rigor Validation - Thousands of Signals"
(.github/workflows/statistical_validation.yml) failed on real closed-trade
returns. The real book IS negative, but three of the four checks were also
mathematically misspecified, so they returned False (or True) regardless of the
data:

* PSR was fed the ANNUALIZED Sharpe (x sqrt(252)) instead of the
  per-observation Sharpe, and `comprehensive_validation` passed scipy's
  EXCESS kurtosis (`stats.kurtosis`, normal == 0) where Bailey & Lopez de
  Prado's variance term expects PEARSON kurtosis (normal == 3). Both
  distortions make the variance term negative for strong edges; the guard then
  returns 0.5, so `psr > 0.95` was impossible even for a +16 Sharpe series.
* Monte Carlo resampled the RAW returns, so every "shuffled" draw kept the
  observed mean and the Sharpe percentile was ~50 for any edge at all
  (positive or negative). The check could never pass.
* `minimum_sample_size` ignored its `expected_sharpe` argument and returned
  `ceil((1.96 / sqrt(252) / 0.5)^2) == 1` for every input, so the
  `n >= minimum_sample` check always passed.

These tests pin:
1. the mathematical definitions of each check on inputs with a known answer,
2. that a strongly positive edge passes all 4 checks when n is sufficient,
3. that the real closed-trade book still fails (the gate is NOT weakened).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from scipy import stats


def _load_root_validator():
    path = Path(__file__).resolve().parents[1] / "statistical_validator.py"
    spec = importlib.util.spec_from_file_location("_root_statistical_validator_checks", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ───────────────────────────────────────────────────────────── PSR definition ─
def test_psr_matches_bailey_lopez_de_prado_definition():
    """PSR = Phi((SR_pp - SR*) * sqrt(n-1) / sqrt(1 - skew*SR_pp + ((kurt-1)/4)*SR_pp^2))

    with PER-OBSERVATION Sharpe and PEARSON kurtosis (normal == 3).
    """
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)

    sr_pp, n, skew, kurt_pearson = 0.10, 100, 0.0, 3.0
    expected_var = 1 - skew * sr_pp + ((kurt_pearson - 1) / 4) * sr_pp ** 2
    expected_z = sr_pp * np.sqrt(n - 1) / np.sqrt(expected_var)
    expected = stats.norm.cdf(expected_z)

    got = v.probabilistic_sharpe_ratio(sr_pp, 0.0, n, skew, kurt_pearson)
    assert got == pytest.approx(expected, rel=1e-12)
    assert got > 0.5


def test_psr_is_high_for_strong_positive_edge():
    """A strongly positive edge must give PSR > 0.95.

    Pre-fix, passing the annualized Sharpe (+16) made the variance term
    negative and the guard returned 0.5.
    """
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)
    rng = np.random.default_rng(1)
    returns = rng.normal(0.01, 0.01, 500)

    sr_pp = returns.mean() / returns.std()
    psr = v.probabilistic_sharpe_ratio(
        sr_pp, 0.0, len(returns),
        stats.skew(returns), stats.kurtosis(returns, fisher=False),
    )
    assert psr > 0.95


def test_psr_is_low_for_real_negative_book():
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)
    returns = mod.load_returns(
        Path(__file__).resolve().parents[1] / "alpha_engine" / "data" / "closed_picks.json"
    )
    assert len(returns) > 30
    psr = v.probabilistic_sharpe_ratio(
        returns.mean() / returns.std(), 0.0, len(returns),
        stats.skew(returns), stats.kurtosis(returns, fisher=False),
    )
    assert psr < 0.05


# ─────────────────────────────────────────────────────── minimum sample size ─
def test_minimum_sample_size_is_not_trivially_one():
    """`minimum_sample_size` must reflect Lo's Sharpe standard error.

    With 252 periods/year and 95% confidence, precision +/-0.5:
        n = (1.96 / 0.5)^2 * 252 = 3872.19 -> 3873
    The pre-fix implementation returned 1 for every input.
    """
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)
    z = stats.norm.ppf(0.975)
    assert v.minimum_sample_size(0.0) == int(np.ceil((z / 0.5) ** 2 * 252.0))
    assert v.minimum_sample_size(0.0) == 3873
    assert v.minimum_sample_size(0.0) > 1000


def test_minimum_sample_size_grows_with_sharpe_magnitude_but_not_sign():
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)
    n0 = v.minimum_sample_size(0.0)
    n_pos = v.minimum_sample_size(2.0)
    n_neg = v.minimum_sample_size(-2.0)
    assert n_pos > n0
    assert n_pos == n_neg  # variance depends on SR^2


def test_minimum_sample_check_fails_for_500_observations():
    mod = _load_root_validator()
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=10)
    assert 501 < v.minimum_sample_size(-8.641)


# ────────────────────────────────────────────────────────── Monte Carlo null ─
def test_monte_carlo_positive_edge_is_significant():
    """Under the zero-mean null, a positive-edge series must rank in the top 5%.

    Pre-fix, raw-return resampling kept the observed mean so percentile was ~50.
    """
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=500)
    rng = np.random.default_rng(2)
    returns = rng.normal(0.01, 0.01, 500)
    mc = v.monte_carlo_simulation(returns)
    assert mc["sharpe_percentile"] > 95
    assert mc["is_significant"] is True
    assert mc["prob_profit"] == pytest.approx(1.0)


def test_monte_carlo_negative_edge_is_not_significant():
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=500)
    rng = np.random.default_rng(3)
    returns = rng.normal(-0.01, 0.01, 500)
    mc = v.monte_carlo_simulation(returns)
    assert mc["sharpe_percentile"] < 5
    assert mc["is_significant"] is False
    assert mc["prob_profit"] == pytest.approx(0.0)


def test_monte_carlo_zero_mean_percentile_not_extreme():
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=10, n_monte_carlo=500)
    rng = np.random.default_rng(4)
    returns = rng.normal(0.0, 0.01, 500)
    mc = v.monte_carlo_simulation(returns)
    assert 5 < mc["sharpe_percentile"] < 95
    assert mc["is_significant"] is False


# ──────────────────────────────────────────────────────────── end-to-end gate ─
def test_comprehensive_validation_positive_edge_with_enough_samples_passes():
    """A +0.5%/trade edge on 6000 observations must satisfy all 4 checks.

    This is the false-negative guard: pre-fix this only got 2/4 (MC and PSR
    always failed).
    """
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=500, n_monte_carlo=500)
    rng = np.random.default_rng(7)
    returns = rng.normal(0.005, 0.02, 6000)

    res = v.comprehensive_validation(returns)
    assert res["sample_size"] == 6000
    assert res["sharpe_ratio"] > 0
    assert res["monte_carlo"]["is_significant"] is True
    assert res["bootstrap"]["is_significant"] is True
    assert res["psr"] > 0.95
    assert res["sample_size"] >= res["minimum_sample"]
    assert res["checks_passed"] == 4
    assert res["total_checks"] == 4
    assert res["is_validated"] is True


def test_comprehensive_validation_positive_edge_but_too_few_samples_is_not_validated():
    """Strong edge, n=500 (< minimum_sample) must fail the sample-size check only."""
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=500, n_monte_carlo=500)
    rng = np.random.default_rng(8)
    returns = rng.normal(0.01, 0.01, 500)

    res = v.comprehensive_validation(returns)
    assert res["sample_size"] < res["minimum_sample"]
    assert res["checks_passed"] == 3
    assert res["is_validated"] is False


def test_real_closed_picks_remain_not_validated():
    """The real book has negative returns: the gate must stay red.

    Pins the honest verdict so a future change cannot make this green by
    weakening a threshold.
    """
    mod = _load_root_validator()
    np.random.seed(42)
    v = mod.StatisticalValidator(n_bootstrap=500, n_monte_carlo=500)
    returns = mod.load_returns(
        Path(__file__).resolve().parents[1] / "alpha_engine" / "data" / "closed_picks.json"
    )

    res = v.comprehensive_validation(returns)
    assert res["sharpe_ratio"] < 0
    assert res["psr"] < 0.05
    assert res["monte_carlo"]["is_significant"] is False
    assert res["bootstrap"]["is_significant"] is False
    assert res["is_validated"] is False
    assert res["checks_passed"] < res["total_checks"]


def test_comprehensive_validation_is_deterministic_with_seed():
    mod = _load_root_validator()
    rng = np.random.default_rng(9)
    returns = rng.normal(0.01, 0.01, 200)
    runs = []
    for _ in range(2):
        np.random.seed(42)
        v = mod.StatisticalValidator(n_bootstrap=100, n_monte_carlo=100)
        res = v.comprehensive_validation(returns)
        runs.append((res["psr"], res["monte_carlo"]["sharpe_percentile"], res["checks_passed"]))
    assert runs[0] == runs[1]
