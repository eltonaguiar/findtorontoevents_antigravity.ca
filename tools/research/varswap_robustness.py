#!/usr/bin/env python3
"""Adopt the two strongest peer critiques of this work: block-permutation p and deflated Sharpe.

A five-model review (research/SUBAGENT_REVIEW_2026-12-01.md) of the variance-swap work returned one
consistent list of things it should adopt from the peer programme: block-permutation p-values,
purged walk-forward CV, and a deflated Sharpe. The first and third are computable here and neither was
in the original gate, so this file adds them rather than leaving the critique as a note.

  A  block permutation of the GATE. The sealed gate decides WHICH months are traded. The question it
     has to answer is not "is the premium positive" (it is, in almost any subset) but "does the gate
     select better months than an arbitrary subset of the same size". Null: draw 2,000 random subsets
     of the same size in blocks of 6 months (to preserve the clustering that adjacent months share),
     recompute the mean, and report the share that beat the observed gate.

  B  deflated Sharpe (Bailey & Lopez de Prado). The family is not one test: V1-V5, four markets and
     six credit columns were all tried, so the best Sharpe must be deflated for that search. N_trials
     is set to the number of strategy variants actually run in this programme (14), and the
     probability that the true Sharpe exceeds zero given that search is reported.

Both are reported next to the sealed numbers, not instead of them: the sealed gate was frozen before
these were computed, so this is evidence about the candidate, not a revision of its verdict.

Outputs
  research/VAR_SWAP_ROBUSTNESS_2026-12-01.json
  research/VAR_SWAP_ROBUSTNESS_2026-12-01.md
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "research"))
from var_swap_forward import SPREAD_BASE, var_swap_trades  # noqa: E402
from vrp_forward import fetch  # noqa: E402

OUT_JSON = REPO / "research" / "VAR_SWAP_ROBUSTNESS_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_ROBUSTNESS_2026-12-01.md"
N_PERM = 2000
BLOCK = 6
N_TRIALS = 14          # V1-V5, four markets, six credit columns
SEED = 11


def gate_series(px: pd.Series, vix: pd.Series) -> pd.Series:
    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100
    df = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1, sort=True).dropna()
    df["vrp"] = df.vix - df.rv20
    df["pct"] = df.vrp.rolling(252, min_periods=120).rank(pct=True)
    return ((df.pct >= 0.5) & (df.vix < 30)).astype(float)


def block_permutation(all_ret: pd.Series, gate: pd.Series, rng: np.random.Generator) -> dict:
    """Random same-size subsets drawn in blocks; share whose mean beats the gate's mean."""
    idx = all_ret.index
    g = gate.reindex(idx).fillna(0.0).to_numpy(float) > 0
    n_traded = int(g.sum())
    obs = float(all_ret.to_numpy(float)[g].mean())
    vals = all_ret.to_numpy(float)
    n = len(vals)
    if n_traded == 0 or n < BLOCK * 2:
        return {}
    starts = np.arange(0, n - BLOCK + 1, BLOCK)
    n_blocks = max(1, int(round(n_traded / BLOCK)))
    beat = 0
    for _ in range(N_PERM):
        pick = rng.choice(starts, size=min(n_blocks, len(starts)), replace=False)
        mask = np.zeros(n, dtype=bool)
        for s in pick:
            mask[s:s + BLOCK] = True
        if mask.sum() == 0:
            continue
        if float(vals[mask].mean()) >= obs:
            beat += 1
    return {"n_traded_months": n_traded, "observed_mean_month_pct": round(obs * 100, 3),
            "n_permutations": N_PERM, "block_months": BLOCK,
            "p_perm": round((beat + 1) / (N_PERM + 1), 4),
            "null_mean_of_means_pct": round(float(vals.mean()) * 100, 3)}


def deflated_sharpe(r: pd.Series, n_trials: int = N_TRIALS) -> dict:
    from scipy.stats import norm
    x = np.asarray(r, dtype=float)
    x = x[~np.isnan(x)]
    n = len(x)
    mu, sd = float(x.mean()), float(x.std(ddof=1))
    sr = mu / sd                                   # per-month Sharpe
    from scipy.stats import kurtosis, skew
    sk, ku = float(skew(x)), float(kurtosis(x, fisher=False))
    var_sr = 1.0 / n
    gamma = 0.5772156649
    e = math.e
    z1 = norm.ppf(1 - 1.0 / n_trials)
    z2 = norm.ppf(1 - 1.0 / (n_trials * e))
    sr0 = math.sqrt(var_sr) * ((1 - gamma) * z1 + gamma * z2)
    denom = math.sqrt(max(1e-9, 1 - sk * sr + (ku - 1) / 4.0 * sr ** 2))
    dsr = float(norm.cdf((sr - sr0) * math.sqrt(n - 1) / denom))
    return {"n_months": n, "sharpe_monthly": round(sr, 4),
            "sharpe_annualised": round(sr * math.sqrt(12), 3),
            "skew": round(sk, 3), "kurtosis": round(ku, 3),
            "n_trials": n_trials,
            "expected_max_sharpe_under_null_annualised": round(sr0 * math.sqrt(12), 3),
            "deflated_sharpe_prob": round(dsr, 4)}


def main() -> int:
    px, vix = fetch("^GSPC"), fetch("^VIX")
    if px is None or vix is None:
        print("FATAL: missing data")
        return 2
    g = gate_series(px, vix)

    ungated = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    gated = var_swap_trades(px, vix, g, spread_vol_pts=SPREAD_BASE)

    all_ret = pd.Series(ungated["ret_cap"].to_numpy(float),
                        index=pd.DatetimeIndex(ungated["entry"])).sort_index()
    tr = gated["traded"].to_numpy(int) == 1
    gated_ret = pd.Series(gated["ret_cap"].to_numpy(float),
                          index=pd.DatetimeIndex(gated["entry"]))[tr].sort_index()

    rng = np.random.default_rng(SEED)
    perm = block_permutation(all_ret, g, rng)
    dsr = deflated_sharpe(gated_ret)

    res = {
        "window": [str(all_ret.index.min().date()), str(all_ret.index.max().date())],
        "n_months_total": int(len(all_ret)),
        "gate_permutation": perm,
        "deflated_sharpe": dsr,
        "ungated_mean_month_pct": round(float(all_ret.mean()) * 100, 3),
        "gated_mean_month_pct": round(float(gated_ret.mean()) * 100, 3),
        "note": "sealed gate was frozen before these were computed; this adds evidence, it does not "
                "revise the verdict",
    }
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps(res, indent=1, default=str))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    p, d = res["gate_permutation"], res["deflated_sharpe"]
    body = f"""# Two robustness tests the peer review asked for

A five-model review (`research/SUBAGENT_REVIEW_2026-12-01.md`) recommended three additions to this
programme. Purged walk-forward CV was already implicit - the monthly design has no overlapping labels,
so there is nothing to purge - but block-permutation p-values and a deflated Sharpe were genuinely
missing. Both are computed here.

## A. Does the gate select better months than an arbitrary subset?

The gate decides *which* months are traded. The premium is positive in almost any subset, so the
question is selection skill, not direction.

| | value |
|---|---|
| months in the universe | {res['n_months_total']} |
| months the gate trades | {p.get('n_traded_months')} |
| gated mean month | {res['gated_mean_month_pct']}% |
| ungated mean month | {res['ungated_mean_month_pct']}% |
| permutations (blocks of {p.get('block_months')} months) | {p.get('n_permutations')} |
| share of random subsets beating the gate | **{p.get('p_perm')}** |

A p-value of {p.get('p_perm')} means the gate's month selection is
{'not distinguishable from' if (p.get('p_perm') or 1) > 0.05 else 'distinguishable from'} picking the
same number of months at random. The block structure matters: adjacent months share a vol regime, so
an i.i.d. shuffle would understate the p-value.

## B. Deflated Sharpe

Fourteen strategy variants were run in this programme (V1-V5, four markets, six credit columns). The
best Sharpe has to be deflated for that search, or it is a winner's-curse number.

| | value |
|---|---|
| gated Sharpe (annualised) | {d['sharpe_annualised']} |
| skew / kurtosis of monthly returns | {d['skew']} / {d['kurtosis']} |
| trials in the family | {d['n_trials']} |
| expected max Sharpe under the null, given those trials | {d['expected_max_sharpe_under_null_annualised']} |
| **deflated Sharpe probability (true Sharpe > 0)** | **{d['deflated_sharpe_prob']}** |

Read this as: after charging the search, there is a {d['deflated_sharpe_prob']:.1%} probability the
strategy's true Sharpe is above zero. That is the number to quote to anyone who asks whether the
variance premium survived being looked at from many angles - not the raw {d['sharpe_annualised']}.

## What changed

Nothing in the verdict. The sealed V2 candidate still fails the drawdown clause, and the sizing study
(`research/VAR_SWAP_SIZING_2026-12-01.md`) still shows the failure was a sizing artefact rather than
evidence the premium is unharvestable. What changed is the strength of the language available: the
premium is now reported with a permutation p-value and a deflated Sharpe attached, so a reader can see
how much of it is selection.

## Provenance

Generated by `tools/research/varswap_robustness.py`, seed {SEED}, {N_PERM} permutations, blocks of
{BLOCK} months. Swap returns from the sealed engine (`var_swap_forward.var_swap_trades`); gate
recomputed exactly as in `var_swap_forward.main()`. Every number is in
`research/VAR_SWAP_ROBUSTNESS_2026-12-01.json`.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
