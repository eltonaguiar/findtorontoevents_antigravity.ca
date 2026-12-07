#!/usr/bin/env python3
"""Power analysis for EQ-09 (low_vol_anomaly) in docs/strategy_hub/prereg_forward_5survivors.json.

Question: the registration set required_n=24 (24 monthly rebalances = 2 years) while the
acceptance rule demands t >= 2. Is 24 bars enough? What forward count makes the gate
meaningful, given the out-of-sample evidence already filed?

Inputs (frozen from the registration's non_overlap_and_oos block):
  oos_n = 90, oos_mean_net_pct = 1.488, oos_t = 2.28
  implied per-trade sd = mean * sqrt(n) / t = 6.1914 pp

Power is the exact two-sided one-sample t power (scipy non-central t), alpha=0.05.
Run: python power_eq09.py
"""
import json
import math

from scipy import stats

MEAN = 1.488          # OOS mean net, pp per trade
N_OOS = 90
T_OOS = 2.28
ALPHA = 0.05
SD = MEAN * math.sqrt(N_OOS) / T_OOS


def t_crit(alpha, df):
    return stats.t.ppf(1 - alpha / 2, df)


def expected_t(n, mean=MEAN, sd=SD):
    return mean / (sd / math.sqrt(n))


def power_t(n, mean=MEAN, sd=SD, alpha=ALPHA):
    df = n - 1
    nc = expected_t(n, mean, sd)
    crit = t_crit(alpha, df)
    return float(stats.nct.sf(crit, df, nc) + stats.nct.cdf(-crit, df, nc))


def n_for_power(target, mean=MEAN, sd=SD, alpha=ALPHA, n_max=100000):
    n = 2
    while n <= n_max:
        if power_t(n, mean, sd, alpha) >= target:
            return n
        n += 1
    return None


points = {}
for n in (24, 36, 48, 60, 72, 84, 90, 96, 120, 138, 144):
    points[str(n)] = {
        "expected_t": round(expected_t(n), 3),
        "power_alpha05": round(power_t(n), 3),
        "t_crit_alpha05": round(t_crit(ALPHA, n - 1), 3),
    }

out = {
    "schema": "prereg-power-analysis/v1",
    "candidate": "EQ-09",
    "strategy": "low_vol_anomaly",
    "registration": "docs/strategy_hub/prereg_forward_5survivors.json",
    "evidence_block": "non_overlap_and_oos",
    "inputs": {
        "oos_n": N_OOS,
        "oos_mean_net_pct": MEAN,
        "oos_t": T_OOS,
        "implied_sd_pct": round(SD, 4),
        "alpha": ALPHA,
        "test": "two-sided one-sample t (exact non-central t power)",
        "unit": "forward monthly rebalance bars",
    },
    "points": points,
    "n_for_expected_t_2": math.ceil((2 * SD / MEAN) ** 2),
    "n_for_power": {
        "0.50": n_for_power(0.50),
        "0.70": n_for_power(0.70),
        "0.80": n_for_power(0.80),
    },
    "decision": {
        "old_required_n": 24,
        "chosen_required_n": 72,
        "reason": (
            "24 bars gives expected t=1.177 (power 0.204) at the filed OOS effect, so a t>=2 "
            "acceptance rule would be decided mostly by noise. 72 bars (6 years) is the smallest "
            "whole-year count at or above the reviewer's 60-bar floor where the filed OOS effect "
            "makes t>=2 the expected outcome (t=2.039, power 0.521). 60 bars still leaves the gate "
            "underpowered (t=1.862, power 0.449); 80% power needs 138 bars (11.5 years), which the "
            "review's falsifier-reachability rule rejects. 72 is therefore the shortest window that "
            "is both reachable and consistent with the t>=2 bar; the registration states that the "
            "gate is t>=2-expected, not 80%-powered."
        ),
    },
    "caveat": (
        "The implied sd is derived from the filed OOS mean and t (sd = mean*sqrt(n)/t), not from "
        "the raw trade list; if the forward portfolio variance differs the power shifts, so the "
        "registration reports the expected t at the checkpoint rather than assuming it."
    ),
}

print(json.dumps(out, indent=1, ensure_ascii=False))
