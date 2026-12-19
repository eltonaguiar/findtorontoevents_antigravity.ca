"""Validation statistics for strategy research.

Corrected implementations of the metrics quoted in the external framework review
(2026-12-19):

- ``deflated_sharpe_ratio`` - DSR as a PROBABILITY (conventional gate >= 0.95),
  Bailey/Lopez de Prado. Not "> 0" and not "> 0.5": under the null DSR ~ 0.5 by
  construction, so 0.5 is a coin flip, not a pass.
- ``expected_max_sharpe`` - SR0, the expected best Sharpe under the null for N trials.
- ``min_track_record_length`` - one-sided MinTRL with skew/kurtosis correction.
- ``purged_kfold_indices`` - purged + embargoed CV splits for serially correlated,
  overlapping-label time series.

Kurtosis convention: RAW (non-excess) kurtosis everywhere, matching the formulas
(normal = 3.0).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.stats import norm

EULER_GAMMA = 0.5772156649015329


def expected_max_sharpe(trial_srs) -> float:
    """Expected maximum Sharpe under the null over N trials (SR0).

    Uses the spread of the trial Sharpes: a family of near-identical trial results
    earns a small deflation, a wide grid earns a large one.
    """
    a = np.asarray(list(trial_srs), dtype=float)
    n = len(a)
    if n < 2:
        return 0.0
    var = float(a.var(ddof=1))
    return math.sqrt(var) * ((1 - EULER_GAMMA) * norm.ppf(1 - 1 / n)
                             + EULER_GAMMA * norm.ppf(1 - 1 / (n * math.e)))


def deflated_sharpe_ratio(sr: float, trial_srs, n_obs: int,
                         skew: float = 0.0, kurt: float = 3.0) -> float:
    """Probability that the true Sharpe > 0 after deflating for trials and non-normality.

    All Sharpes in the same (per-period) units. ``kurt`` is RAW kurtosis.
    Gate convention: >= 0.95.
    """
    sr0 = expected_max_sharpe(trial_srs)
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    z = (sr - sr0) * math.sqrt(max(1, n_obs - 1)) / denom
    return float(norm.cdf(z))


def min_track_record_length(sr: float, skew: float = 0.0, kurt: float = 3.0,
                            z: float = 1.645) -> float | None:
    """Minimum observations for the Sharpe to be > 0 at one-sided confidence ``z``.

    Returns None when sr <= 0 (unbounded track record would be needed).
    ``kurt`` is RAW kurtosis.
    """
    if sr <= 0:
        return None
    num = 1 - skew * sr + (kurt - 1) / 4 * sr * sr
    return 1 + num * (z / sr) ** 2


def purged_kfold_indices(n_samples: int, n_splits: int = 5, embargo: int = 0,
                        horizon: int = 0):
    """Yield (train_idx, test_idx) for purged + embargoed K-fold CV.

    ``horizon`` purges training samples whose label window can overlap the test
    block (horizon samples before each test block are dropped), ``embargo`` drops
    that many samples after it (Lopez de Prado, AFML ch. 7).
    """
    idx = np.arange(n_samples)
    fold = n_samples // n_splits
    for k in range(n_splits):
        a = k * fold
        b = (k + 1) * fold if k < n_splits - 1 else n_samples
        test = idx[a:b]
        mask = np.ones(n_samples, dtype=bool)
        mask[a:b] = False
        mask[max(0, a - horizon):b] = False
        mask[b:min(n_samples, b + embargo)] = False
        yield idx[mask], test
