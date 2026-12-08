#!/usr/bin/env python3
"""Canonical Deflated Sharpe Ratio (Bailey & Lopez de Prado, 2014).

THIS FILE IS THE SINGLE IMPLEMENTATION OF THE PROMOTION PATH'S DEFLATED
SHARPE. The same bytes are vendored into the two repositories that publish a
DSR:

    findtorontoevents_antigravity.ca : alpha_engine/dsr_v2.py
    antigravity_review_Nov192026    : tools/dsr_v2.py

Do not edit one copy without copying the file verbatim and regenerating
tests/fixtures/dsr_v2_fixture.json (its ``impl_sha256`` is the LF-normalised
sha256 of this file, so a drift fails the fixture test in BOTH repos).

Formula, spelled out
--------------------
All moments are population moments (ddof=0), per trade, on ``net_pct``:

    n      = len(nets)
    sd     = sqrt(sum((x - mean)^2) / n)
    sr     = mean / sd                       per-trade Sharpe, NOT annualised
    skew   = sum(((x - mean) / sd)^3) / n    population skewness
    kurt   = sum(((x - mean) / sd)^4) / n    population kurtosis (NOT excess)
    denom  = sqrt(max(eps, 1 - skew*sr + (kurt - 1)/4 * sr^2))
    DSR    = Phi((sr - sr0) * sqrt(n - 1) / denom)

``sr0`` is the expected maximum of ``N`` null Sharpes at unit dispersion,
multiplied by the dispersion:

    bracket(N) = (1 - g) * PhiInv(1 - 1/N) + g * PhiInv(1 - 1/(N*e))
    g          = 0.5772156649015329 (Euler-Mascheroni)

Two admissible dispersions, and they are NOT interchangeable:

    basis="row-variance"       V = 1/n,   sr0 = bracket(N) * sqrt(V)
        The null variance of one per-trade Sharpe estimator (iid, true SR=0).
        This is the hub's published convention: deflated_sharpe() as minted by
        alpha_engine/audit3_tribunal.py and by the review's dsr_mint.py.

    basis="cross-sectional"    V = supplied, sr0 = sqrt(V) * bracket(N)
        The measured cross-sectional variance of trial Sharpes across the
        board (contract: V = 0.0273, SD = 0.1651).  This is the sensitivity
        surface in docs/dsr_sensitivity.json, not the row-level gate basis.

The square-root terms are the same in both: the DSR's outer scale is
sqrt(n - 1) and the bracket scales the dispersion, never sqrt(n).
"""
from __future__ import annotations

import math
import statistics

IMPL_VERSION = "dsr-v2.0.0"
BASIS_ROW_VARIANCE = "row-variance"
BASIS_CROSS_SECTIONAL = "cross-sectional"
BASES = (BASIS_ROW_VARIANCE, BASIS_CROSS_SECTIONAL)

#: The deflated_sharpe floor: below this many trades the hub publishes no DSR.
MIN_N = 10
#: Gamma in the expected-maximum bracket.
EULER_GAMMA = 0.5772156649015329


def norm_cdf(x: float) -> float:
    """Standard normal CDF."""
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_ppf(p: float):
    """Acklam's inverse normal CDF (|error| < 1.15e-9)."""
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00)
    plow, phigh = 0.02425, 1.0 - 0.02425
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    if p > phigh:
        q = math.sqrt(-2.0 * math.log(1.0 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
                ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0)


def bracket(n_trials: int) -> float:
    """Expected maximum of n_trials null Sharpes at unit dispersion."""
    n = float(n_trials)
    return ((1.0 - EULER_GAMMA) * norm_ppf(1.0 - 1.0 / n)
            + EULER_GAMMA * norm_ppf(1.0 - 1.0 / (n * math.e)))


def row_stats(nets, ddof: int = 0):
    """Per-trade Sharpe and shape moments for one series.

    ``ddof=0`` is the hub convention. ``ddof=1`` is kept for the published
    cross-sectional sensitivity table, which has always used the sample
    standard deviation; the difference is sqrt(n/(n-1)) in the Sharpe and is
    disclosed in docs/dsr_sensitivity.json rather than hidden.
    """
    n = len(nets)
    if n < MIN_N:
        return None
    sd = statistics.pstdev(nets) if ddof == 0 else statistics.stdev(nets)
    if sd <= 1e-12:
        return None
    mu = statistics.mean(nets)
    z = [(x - mu) / sd for x in nets]
    skew = sum(x ** 3 for x in z) / n
    kurt = sum(x ** 4 for x in z) / n
    denom = math.sqrt(max(1e-12, 1.0 - skew * (mu / sd) + (kurt - 1.0) / 4.0 * (mu / sd) ** 2))
    return {"n": n, "mean": mu, "sd": sd, "sr": mu / sd, "skew": skew,
            "kurt": kurt, "denom": denom}


def deflated_sharpe(nets, n_trials: int, basis: str = BASIS_ROW_VARIANCE,
                    v: float | None = None, min_n: int = MIN_N):
    """Deflated Sharpe from per-trade net returns.

    ``basis="row-variance"`` (default) uses V = 1/n.  ``basis="cross-sectional"``
    requires an explicit ``v`` (the measured variance of trial Sharpes).
    Returns ``None`` when the sample is too small, degenerate, or the trial
    count cannot express a multiplicity correction (N < 2).
    """
    if basis not in BASES:
        raise ValueError("basis must be one of %r, got %r" % (BASES, basis))
    n = len(nets)
    if n < min_n or not n_trials or int(n_trials) < 2:
        return None
    st = row_stats(nets, ddof=0)
    if not st:
        return None
    if basis == BASIS_ROW_VARIANCE:
        v_used = 1.0 / n
    else:
        if v is None or not math.isfinite(float(v)) or float(v) <= 0.0:
            raise ValueError("cross-sectional basis needs a positive measured v")
        v_used = float(v)
    sr0 = math.sqrt(v_used) * bracket(int(n_trials))
    z = (st["sr"] - sr0) * math.sqrt(n - 1) / st["denom"]
    return {
        "sharpe": st["sr"],
        "sr0": sr0,
        "dsr": norm_cdf(z),
        "skew": st["skew"],
        "kurtosis": st["kurt"],
        "denom": st["denom"],
        "n": n,
        "n_trials": int(n_trials),
        "basis": basis,
        "v": v_used,
        "sd": math.sqrt(v_used),
        "impl": IMPL_VERSION,
    }
