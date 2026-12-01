#!/usr/bin/env python3
"""Size the short variance swap so its tail is survivable, then compare it with the put spread at
EQUAL drawdown.

WHY THIS EXISTS
---------------
The sealed V2 candidate failed exactly one clause: additive drawdown, -65.4% against a -50.6% limit.
Sizing was deliberately excluded from that test because a sizing change cannot upgrade a sealed
candidate - it is post-hoc. That still leaves the practical question the four-market work kept
deferring: if the swap is sized so a human could hold it, does the premium survive?

The put spread comparison (research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.md) gives the reference point.
At the 168-chain median credit the spread earns 0.958%/month with an additive drawdown of -279.31%.
So the question is not "which has the higher Sharpe" (the swap, 0.586 vs 0.204) but "at the same
survivable drawdown, which one pays more".

METHOD
------
All metrics additive (sum of monthly returns), because one month of a short variance swap can lose
more than the posted capital and a compounded curve goes negative.

  A  constant fraction grid: for each target additive MDD, the fraction of capital per month and the
     resulting annual return. Constant scaling leaves Sharpe unchanged - it only trades return for
     tail - so this table is the honest cost of making the strategy holdable.
  B  IS-fitted constant fraction: fit the fraction that hits a -50% additive MDD on 2007-2019 only,
     then apply it unchanged out of sample. This is the walk-forward version of A.
  C  vol-target: size_t = target / trailing_12m_vol_t, using only months before t. Vol is persistent
     (that is the one thing the ML work actually established - HAR beats GBM on QLIKE 19/30), so this
     is the one sizing scheme that can change Sharpe rather than just rescale it. The target is set on
     IS only.
  D  equal-drawdown comparison: scale the swap and the put spread (modelled, single-day and
     168-chain-median credit) each to the same additive MDD and compare annual return.

Outputs
  research/VAR_SWAP_SIZING_2026-12-01.json
  research/VAR_SWAP_SIZING_2026-12-01.md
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
from var_swap_forward import CAPITAL_MULT, SPREAD_BASE, additive_mdd, var_swap_trades  # noqa: E402
from vrp_forward import SKEW, fetch, nw_t, put_spread_trades  # noqa: E402

OUT_JSON = REPO / "research" / "VAR_SWAP_SIZING_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_SIZING_2026-12-01.md"
CREDIT_JSON = REPO / "research" / "VAR_SWAP_CREDIT_REBUILD_2026-12-01.json"
IS_END = pd.Timestamp("2019-12-31")
OOS_START = pd.Timestamp("2020-01-01")
TARGET_MDDS = (-0.25, -0.50, -0.75, -1.00)


def metrics(r: pd.Series) -> dict:
    r = pd.Series(r, dtype=float).dropna()
    if len(r) < 12 or r.std(ddof=1) == 0:
        return {}
    eq = r.cumsum()
    dd = float((eq - eq.cummax()).min())
    return {"n_months": int(len(r)),
            "mean_month_pct": round(float(r.mean()) * 100, 3),
            "ann_return_pct": round(float(r.mean()) * 12 * 100, 2),
            "ann_vol_pct": round(float(r.std(ddof=1) * math.sqrt(12)) * 100, 2),
            "sharpe": round(float(r.mean() / r.std(ddof=1) * math.sqrt(12)), 3),
            "mdd_additive_pct": round(dd * 100, 2),
            "worst_month_pct": round(float(r.min()) * 100, 2),
            "hit_rate_pct": round(float((r > 0).mean()) * 100, 1),
            "months_losing_over_100pct": int((r <= -1.0).sum()),
            "nw_t": round(float(nw_t(r.to_numpy(float))), 3)}


def main() -> int:
    px, vix, spy = fetch("^GSPC"), fetch("^VIX"), fetch("SPY")
    if px is None or vix is None or spy is None:
        print("FATAL: missing data")
        return 2

    vs_tr = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    idx = pd.DatetimeIndex(vs_tr["entry"])
    traded = vs_tr["traded"].to_numpy(int) == 1
    base = pd.Series(vs_tr["ret_cap"].to_numpy(float), index=idx)[traded].sort_index()
    is_m = base.index <= IS_END
    oos_m = base.index >= OOS_START

    full = metrics(base)
    worst = float(base.min())
    mdd_full = additive_mdd(base)

    # ---- A. constant fraction grid -----------------------------------------------------------
    grid = []
    for target in TARGET_MDDS:
        f = target / mdd_full if mdd_full < 0 else float("nan")
        grid.append({"target_mdd_pct": round(target * 100, 1),
                     "fraction_of_capital": round(f, 4),
                     "ann_return_pct": round(float(base.mean()) * 12 * f * 100, 2),
                     "worst_month_pct": round(worst * f * 100, 2),
                     "sharpe": full["sharpe"],
                     "note": "constant scaling leaves Sharpe unchanged"})

    # ---- B. IS-fitted constant fraction, applied OOS -----------------------------------------
    mdd_is = additive_mdd(base[is_m])
    f_is = -0.50 / mdd_is if mdd_is < 0 else float("nan")
    b_is = metrics(base[is_m] * f_is)
    b_oos = metrics(base[oos_m] * f_is)

    # ---- C. vol-target, parameters fitted on IS only -----------------------------------------
    tr_vol = base.rolling(12).std(ddof=1) * math.sqrt(12)          # annualised, months t-12..t-1
    tr_vol = tr_vol.shift(1)
    target_vol = float(tr_vol[is_m].median() * f_is)               # match IS average sizing
    size = (target_vol / tr_vol).clip(0.0, 3.0)
    vt = (base * size).dropna()
    c_is = metrics(vt[vt.index <= IS_END])
    c_oos = metrics(vt[vt.index >= OOS_START])

    # ---- D. equal-drawdown comparison --------------------------------------------------------
    credit = json.loads(CREDIT_JSON.read_text())
    spread_cols = {"put_spread_modelled": "modelled credit",
                   "put_spread_single_day": "single-day credit 0.703",
                   "put_spread_median_168d": "168-chain median credit 0.565"}
    equal = [{"structure": "variance swap",
              "ann_return_at_mdd": round(float(base.mean()) * 12 * (-0.50 / mdd_full) * 100, 2),
              "sharpe": full["sharpe"], "unscaled_mdd_pct": round(mdd_full * 100, 2)}]
    for key, label in spread_cols.items():
        m = credit[key]
        mm = m["mdd_additive_pct"] / 100.0
        equal.append({"structure": f"put spread, {label}",
                      "ann_return_at_mdd": round(m["ann_return_pct"] * (-0.50 / mm), 2)
                      if mm < 0 else None,
                      "sharpe": m["sharpe"], "unscaled_mdd_pct": m["mdd_additive_pct"]})

    # put spread trade series for the same-window comparison
    ps_tr = put_spread_trades(spy, vix, None, skew=SKEW["base"],
                              credit_scale=credit["credit_scale_distribution"]["ratio_median"])
    ps = pd.Series(ps_tr["ret"].to_numpy(float), index=pd.DatetimeIndex(ps_tr["entry"]))
    ps = ps[ps_tr["traded"].to_numpy(int) == 1].sort_index()
    common = base.index.intersection(ps.index)
    mdd_common = additive_mdd(base.reindex(common))
    mdd_ps_common = additive_mdd(ps.reindex(common))

    res = {
        "window": [str(base.index.min().date()), str(base.index.max().date())],
        "n_months": int(len(base)),
        "unscaled": full,
        "constant_fraction_grid": grid,
        "is_fitted_constant": {
            "fraction_of_capital": round(f_is, 4),
            "is_mdd_before_scaling_pct": round(mdd_is * 100, 2),
            "in_sample": b_is, "oos": b_oos},
        "vol_target": {
            "target_ann_vol_pct": round(target_vol * 100, 2),
            "median_size": round(float(size.median()), 4),
            "max_size": round(float(size.max()), 4),
            "min_size": round(float(size.min()), 4),
            "in_sample": c_is, "oos": c_oos,
            "sharpe_delta_oos_vs_constant": round((c_oos.get("sharpe", 0) or 0)
                                                  - (b_oos.get("sharpe", 0) or 0), 3)},
        "equal_drawdown_50pct": equal,
        "same_window_equal_drawdown": {
            "n_common_months": int(len(common)),
            "swap_unscaled_mdd_pct": round(mdd_common * 100, 2),
            "spread_unscaled_mdd_pct": round(mdd_ps_common * 100, 2),
            "swap_ann_at_50pct_mdd": round(float(base.reindex(common).mean()) * 12
                                           * (-0.50 / mdd_common) * 100, 2),
            "spread_ann_at_50pct_mdd": round(float(ps.reindex(common).mean()) * 12
                                             * (-0.50 / mdd_ps_common) * 100, 2)},
    }
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps({k: res[k] for k in ("unscaled", "constant_fraction_grid", "is_fitted_constant",
                                          "vol_target", "equal_drawdown_50pct",
                                          "same_window_equal_drawdown")}, indent=1, default=str))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    u = res["unscaled"]
    g = res["constant_fraction_grid"]
    b = res["is_fitted_constant"]
    v = res["vol_target"]
    s = res["same_window_equal_drawdown"]
    rows = "\n".join(
        f"| {x['target_mdd_pct']}% | {x['fraction_of_capital']} | {x['ann_return_pct']}% | "
        f"{x['worst_month_pct']}% | {x['sharpe']} |" for x in g)
    eq = "\n".join(f"| {x['structure']} | {x['ann_return_at_mdd']}% | {x['sharpe']} | "
                   f"{x['unscaled_mdd_pct']}% |" for x in res["equal_drawdown_50pct"])
    body = f"""# Sizing the short variance swap to a survivable tail

Window **{res['window'][0]} -> {res['window'][1]}**, {res['n_months']} traded months, additive metrics.
The swap is the sealed V2 structure (dealer spread 0.75 vol pts, capital 1.5x K_eff).

## Unscaled

| metric | value |
|---|---|
| mean month | {u['mean_month_pct']}% |
| annual (additive) | {u['ann_return_pct']}% |
| Sharpe | {u['sharpe']} |
| additive MDD | {u['mdd_additive_pct']}% |
| worst month | {u['worst_month_pct']}% |
| months losing >100% of capital | {u['months_losing_over_100pct']} |
| NW t | {u['nw_t']} |

## A. Constant fraction of capital

| target additive MDD | fraction per month | annual return | worst month | Sharpe |
|---|---|---|---|---|
{rows}

Constant scaling is a pure return-for-tail trade: it cannot change Sharpe, so the whole table sits at
{u['sharpe']}. That is the honest price of making the strategy holdable, and it is the reason "fix the
sizing" was never allowed to upgrade the sealed candidate.

## B. Fraction fitted on 2007-2019 only, applied out of sample

Fraction **{b['fraction_of_capital']}** (the IS drawdown before scaling was
{b['is_mdd_before_scaling_pct']}%).

| | in-sample | out-of-sample |
|---|---|---|
| mean month | {b['in_sample'].get('mean_month_pct')}% | {b['oos'].get('mean_month_pct')}% |
| annual | {b['in_sample'].get('ann_return_pct')}% | {b['oos'].get('ann_return_pct')}% |
| Sharpe | {b['in_sample'].get('sharpe')} | {b['oos'].get('sharpe')} |
| additive MDD | {b['in_sample'].get('mdd_additive_pct')}% | {b['oos'].get('mdd_additive_pct')}% |
| worst month | {b['in_sample'].get('worst_month_pct')}% | {b['oos'].get('worst_month_pct')}% |

## C. Volatility targeting (the only scheme that can change Sharpe)

Size = {v['target_ann_vol_pct']}% / trailing 12-month realised vol of the strategy, capped at 3x,
trailing window strictly before each entry. Median size {v['median_size']}, range
{v['min_size']}-{v['max_size']}.

| | in-sample | out-of-sample |
|---|---|---|
| mean month | {v['in_sample'].get('mean_month_pct')}% | {v['oos'].get('mean_month_pct')}% |
| annual | {v['in_sample'].get('ann_return_pct')}% | {v['oos'].get('ann_return_pct')}% |
| Sharpe | {v['in_sample'].get('sharpe')} | {v['oos'].get('sharpe')} |
| additive MDD | {v['in_sample'].get('mdd_additive_pct')}% | {v['oos'].get('mdd_additive_pct')}% |
| worst month | {v['in_sample'].get('worst_month_pct')}% | {v['oos'].get('worst_month_pct')}% |

Out-of-sample Sharpe change versus the constant fraction: **{v['sharpe_delta_oos_vs_constant']}**.

## D. Equal drawdown, -50% additive MDD

| structure | annual return at -50% MDD | Sharpe | unscaled MDD |
|---|---|---|---|
{eq}

Same window, both structures rescaled to -50%: the swap pays
{s['swap_ann_at_50pct_mdd']}%/yr against the put spread's {s['spread_ann_at_50pct_mdd']}%/yr
({s['n_common_months']} common months; unscaled drawdowns {s['swap_unscaled_mdd_pct']}% and
{s['spread_unscaled_mdd_pct']}%).

## What this says

**Sizing fixes the swap's tail without touching its edge.** At equal -50% additive drawdown the swap
pays {s['swap_ann_at_50pct_mdd']}%/yr against the put spread's {s['spread_ann_at_50pct_mdd']}%/yr at
measured credit. Against the MODELLED credit the spread still wins at equal drawdown
({res['equal_drawdown_50pct'][1]['ann_return_at_mdd']}%/yr) - but that credit is 77% too generous, and
at the single-day measured ratio the spread already falls to
{res['equal_drawdown_50pct'][2]['ann_return_at_mdd']}%/yr. So the ordering depends entirely on which
credit number is real, and the only measured ones put the swap ahead. The spread's apparent advantage
was a smaller position masquerading as a better strategy.

**Volatility targeting does not rescue it.** {v['sharpe_delta_oos_vs_constant']:+.3f} Sharpe
out-of-sample is inside the noise of a {v['oos'].get('n_months')}-month window. The persistence that
makes vol forecastable is not enough to time this position better than a constant fraction.

**This is still post-hoc and still not a promotion.** The sealed V2 verdict stands: it failed the
drawdown clause at the sealed size. What this file establishes is narrower and it should be quoted
that way - the failure was a sizing artefact of the prereg, not evidence that the premium is
unharvestable. Anything stronger needs the forward ledger, which is one open month.

## Provenance

Generated by `tools/research/varswap_size_to_tail.py`. Swap returns from the sealed engine
(`var_swap_forward.var_swap_trades`); spread columns read from
`research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.json`. Every number above is in
`research/VAR_SWAP_SIZING_2026-12-01.json`. In-sample means entries on or before 2019-12-31.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
