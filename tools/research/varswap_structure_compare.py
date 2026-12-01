#!/usr/bin/env python3
"""Put spread (C5) vs variance swap (V1) over the IDENTICAL months.

Both structures were sold as "harvest the variance risk premium". This asks which one actually carried
the premium and which one carried the tail, on the same entry dates, with both returns expressed per
dollar of posted capital so they are directly comparable:

  variance swap : ret_cap = pi / (1.5 * K_eff)        posted capital = 1.5 * K_eff * vega
  put spread    : ret     = (gross - cost) / width    posted capital = width * 100

Three structures are reported, not two, because the put spread's backtest credit is MODELLED and the
measured chain showed the model is 42.2% too generous (`model_overstatement_pct` in the live ledger
row: modelled 5.86 $/share vs executable 4.12). The third column re-prices every month at that measured
credit ratio, so the reader can see how much of the put spread's apparent edge is the pricing model.

  put_spread_modelled : base skew as sealed in the prereg
  put_spread_measured : same, with credit scaled by 1/1.422 (one live snapshot's ratio)

That scaling is an approximation - it applies a single-day ratio across twenty years - and is labelled
as such. It is still the difference between a claim and a measurement.

Usage
  python3 tools/research/varswap_structure_compare.py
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

OUT_JSON = REPO / "research" / "VAR_SWAP_STRUCTURE_COMPARE_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_STRUCTURE_COMPARE_2026-12-01.md"
VEGA = 100_000.0
IS_END = pd.Timestamp("2019-12-31")
OOS_START = pd.Timestamp("2020-01-01")
MODEL_OVERSTATEMENT = 1.422                     # from the live ledger row
MEASURED_CREDIT_SCALE = 1.0 / MODEL_OVERSTATEMENT


def stats(x: pd.Series, cap: pd.Series | None = None) -> dict:
    x = pd.Series(x, dtype=float).dropna()
    n = len(x)
    if n < 12 or x.std(ddof=1) == 0:
        return {}
    k5 = max(1, int(round(0.05 * n)))
    out = {
        "n_months": int(n),
        "mean_month_pct": round(float(x.mean()) * 100, 3),
        "ann_return_pct": round(float(x.mean()) * 12 * 100, 2),
        "sharpe": round(float(x.mean() / x.std(ddof=1) * math.sqrt(12)), 3),
        "mdd_additive_pct": round(additive_mdd(x) * 100, 2),
        "hit_rate_pct": round(float((x > 0).mean()) * 100, 1),
        "best_month_pct": round(float(x.max()) * 100, 2),
        "worst_month_pct": round(float(x.min()) * 100, 2),
        "worst_5pct_mean_pct": round(float(x.nsmallest(k5).mean()) * 100, 2),
        "months_losing_over_50pct": int((x <= -0.50).sum()),
        "months_losing_over_100pct": int((x <= -1.00).sum()),
        "recovery_months": (round(float(-additive_mdd(x) / x.mean()), 1) if x.mean() > 0 else None),
    }
    if cap is not None:
        out["median_capital_usd"] = round(float(pd.Series(cap).median()), 2)
    return out


def series_of(tr: pd.DataFrame, field: str, cap_field: str | None = None):
    idx = pd.DatetimeIndex(tr["entry"])
    traded = tr["traded"].to_numpy(int) == 1
    s = pd.Series(tr[field].to_numpy(float), index=idx)[traded]
    c = pd.Series(tr[cap_field].to_numpy(float), index=idx)[traded] if cap_field else None
    return s, c


def md_table(res: dict) -> str:
    cols = (("variance_swap", "var swap"), ("put_spread_modelled", "put spread (modelled)"),
            ("put_spread_measured", "put spread (measured credit)"))
    rows = (("mean_month_pct", "mean month %"), ("ann_return_pct", "annual %"),
            ("sharpe", "Sharpe"), ("mdd_additive_pct", "additive MDD %"),
            ("hit_rate_pct", "hit rate %"), ("best_month_pct", "best month %"),
            ("worst_month_pct", "worst month %"), ("worst_5pct_mean_pct", "mean worst 5% %"),
            ("months_losing_over_100pct", "months losing >100%"),
            ("recovery_months", "recovery months"), ("median_capital_usd", "median capital $"))
    lines = ["| metric | " + " | ".join(c[1] for c in cols) + " |",
             "|---|" + "---|" * len(cols)]
    for key, label in rows:
        cells = [str(res.get(c[0], {}).get(key, "-")) for c in cols]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_md(res: dict) -> None:
    p = res["paired"]
    body = f"""# Put spread vs variance swap, identical months

Window **{res['window'][0]} -> {res['window'][1]}**, {res['n_common_months']} months where both
structures could be struck. Returns are per dollar of posted capital, so they are directly comparable.
No month is filled or dropped for convenience.

## All months

{md_table(res)}

## Out-of-sample only (2020-01-01 onwards, {res['oos']['variance_swap']['n_months']} months)

{md_table(res['oos'])}

## Paired difference (var swap minus put spread)

| comparison | mean diff/month % | median diff % | NW t | var swap wins % |
|---|---|---|---|---|
| vs modelled credit | {p['vs_modelled']['mean_diff_month_pct']} | {p['vs_modelled']['median_diff_month_pct']} | {p['vs_modelled']['nw_t']} | {p['vs_modelled']['varswap_wins_pct']} |
| vs measured credit | {p['vs_measured']['mean_diff_month_pct']} | {p['vs_measured']['median_diff_month_pct']} | {p['vs_measured']['nw_t']} | {p['vs_measured']['varswap_wins_pct']} |

## What this says

**The mean is a coin flip; the tails are not.** Against modelled credit the two structures earn almost
identical mean monthly returns ({res['variance_swap']['mean_month_pct']}% vs
{res['put_spread_modelled']['mean_month_pct']}%, paired NW t {p['vs_modelled']['nw_t']}), so no
statement about expected return can separate them. What separates them is the shape: the variance swap's
worst month is {res['variance_swap']['worst_month_pct']}% of posted capital against
{res['put_spread_modelled']['worst_month_pct']}% for the spread, and it has
{res['variance_swap']['months_losing_over_100pct']} months that destroy more than the whole stake versus
{res['put_spread_modelled']['months_losing_over_100pct']} for the spread. The spread's payoff is bounded
by construction; the swap's is not.

**The spread's edge is a pricing assumption.** Re-pricing at the measured credit ratio
({MEASURED_CREDIT_SCALE:.3f} of modelled) drops its mean month to
{res['put_spread_measured']['mean_month_pct']}% and its Sharpe to {res['put_spread_measured']['sharpe']}
from {res['put_spread_modelled']['sharpe']}. Against that column the variance swap wins
{p['vs_measured']['varswap_wins_pct']}% of months. The 42.2% overstatement was measured once, on one
day, so treat the measured column as a bound rather than a backtest - but it is the column that contains
a measurement, and the modelled one contains none.

**Neither is money-ready.** Both carry drawdowns far past any live risk limit, and the one structure that
survives on tail shape does so only after its credit is cut by a third.

## Provenance

Generated by `tools/research/varswap_structure_compare.py`; every number above is read from
`research/VAR_SWAP_STRUCTURE_COMPARE_2026-12-01.json`. The variance swap uses the sealed engine
(`var_swap_forward.var_swap_trades`, dealer spread {SPREAD_BASE} vol pts, capital
{CAPITAL_MULT}x K_eff). The put spread uses `vrp_forward.put_spread_trades` base skew, and the measured
column applies `credit_scale = {MEASURED_CREDIT_SCALE:.4f}` derived from the live ledger row's
`model_overstatement_pct`. In-sample means entries on or before 2019-12-31.
"""
    OUT_MD.write_text(body)


def main() -> int:
    px, vix, spy = fetch("^GSPC"), fetch("^VIX"), fetch("SPY")
    if px is None or vix is None or spy is None:
        print("FATAL: missing ^GSPC/^VIX/SPY data")
        return 2

    vs_tr = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    vs, vs_cap = series_of(vs_tr, "ret_cap")
    vs_cap = pd.Series(CAPITAL_MULT * vs_tr.K_eff.to_numpy(float) * VEGA,
                       index=pd.DatetimeIndex(vs_tr.entry)).reindex(vs.index)

    ps_tr = put_spread_trades(spy, vix, None, skew=SKEW["base"])
    ps, ps_cap = series_of(ps_tr, "ret", "capital")

    ps_tr_m = put_spread_trades(spy, vix, None, skew=SKEW["base"],
                                credit_scale=MEASURED_CREDIT_SCALE)
    psm, psm_cap = series_of(ps_tr_m, "ret", "capital")

    common = vs.index.intersection(ps.index).intersection(psm.index)
    if len(common) < 24:
        print(f"FATAL: only {len(common)} common months")
        return 2
    v, p, pm = vs.reindex(common), ps.reindex(common), psm.reindex(common)

    d_mod, d_meas = v - p, v - pm
    res: dict = {
        "window": [str(common.min().date()), str(common.max().date())],
        "n_common_months": int(len(common)),
        "measured_credit_scale": round(MEASURED_CREDIT_SCALE, 4),
        "variance_swap": stats(v, vs_cap.reindex(common)),
        "put_spread_modelled": stats(p, ps_cap.reindex(common)),
        "put_spread_measured": stats(pm, psm_cap.reindex(common)),
        "paired": {
            "vs_modelled": {"mean_diff_month_pct": round(float(d_mod.mean()) * 100, 3),
                            "median_diff_month_pct": round(float(d_mod.median()) * 100, 3),
                            "nw_t": round(float(nw_t(d_mod.to_numpy(float))), 3),
                            "varswap_wins_pct": round(float((d_mod > 0).mean()) * 100, 1)},
            "vs_measured": {"mean_diff_month_pct": round(float(d_meas.mean()) * 100, 3),
                            "median_diff_month_pct": round(float(d_meas.median()) * 100, 3),
                            "nw_t": round(float(nw_t(d_meas.to_numpy(float))), 3),
                            "varswap_wins_pct": round(float((d_meas > 0).mean()) * 100, 1)},
        },
    }
    for tag, lo, hi in (("in_sample", None, IS_END), ("oos", OOS_START, None)):
        m = common if lo is None else common[common >= lo]
        if hi is not None:
            m = m[m <= hi]
        res[tag] = {"variance_swap": stats(v.reindex(m), vs_cap.reindex(m)),
                    "put_spread_modelled": stats(p.reindex(m), ps_cap.reindex(m)),
                    "put_spread_measured": stats(pm.reindex(m), psm_cap.reindex(m))}

    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps({k: res[k] for k in ("window", "n_common_months", "variance_swap",
                                         "put_spread_modelled", "put_spread_measured", "paired",
                                         "oos")}, indent=1, default=str))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
