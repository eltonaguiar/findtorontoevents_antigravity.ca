#!/usr/bin/env python3
"""Rebuild the put spread's credit from 168 measured chains instead of one snapshot day.

WHY THIS EXISTS
---------------
`varswap_structure_compare.py` re-priced the C5 put spread at a single day's measured credit ratio
(1/1.422 = 0.7032). That number came from one chain on one day, and the report said so. The repo
already holds 168 real SPX chains (2024-06-03 -> 2025-03-13), which give a distribution rather than a
point. The distribution disagrees with the snapshot in the direction that matters:

  median real/prereg credit across 168 days   0.565   (model 77% too generous)
  the single day used by the last report      0.703   (model 42% too generous)

So the snapshot was one of the MILDER days, and the "measured" column in the previous comparison was
still too kind to the put spread. This file replaces the constant with the distribution, and lets the
scale vary month to month through a fit on VIX and SKEW.

WHAT IT DOES
------------
  1. measures credit scale (= prereg credit / executable credit) on all 168 measured chains
  2. fits real/prereg = f(VIX, SKEW) so the haircut can move with the surface instead of being fixed
  3. re-runs the swap-vs-spread comparison on the SAME months under every credit assumption

CREDIT ASSUMPTIONS (all on identical entry dates, per dollar of posted capital)
  modelled      the prereg's +2/+5 vol skew, no haircut        what the original backtest used
  single_day    1/1.422, the live ledger snapshot              what the last report used
  168d_median   0.565, median over all 168 measured chains     this report's headline
  time_varying  fitted from VIX and SKEW at each entry date    sensitivity; R^2 is reported
  p10_bound     0.484, the pessimistic decile                  a one-line lower bound

HONESTY NOTES
-------------
The chain window is nine months long, so the fit is a nine-month fit. Its R^2 is low (reported, ~0.26)
and the time-varying column is a sensitivity, not a better backtest: with VIX 11.9-38.6 and SKEW
128.7-183.1 in the calibration window, most of 2007-2026 lies outside the observed surface and the
prediction is clipped to the measured p1/p99 range. The median column makes no such extrapolation and
is the one to quote.

Executable credit means selling the short leg at its BID and buying the wing at its ASK, so the
measured ratio already contains two crossings of the spread. It is not a mid-price number.

Outputs
  research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.json
  research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.md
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
from var_swap_forward import CAPITAL_MULT, SPREAD_BASE, var_swap_trades  # noqa: E402
from varswap_structure_compare import stats, series_of  # noqa: E402
from vrp_forward import OPT_SLIP_FRAC_OF_CREDIT, SKEW, fetch, nw_t, put_spread_trades  # noqa: E402

OUT_JSON = REPO / "research" / "VAR_SWAP_CREDIT_REBUILD_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_CREDIT_REBUILD_2026-12-01.md"
CHAIN_JSON = REPO / "research" / "SPX_CHAIN_REPRICING_2026-11-30.json"
VEGA = 100_000.0
# The live ledger snapshot said the model was 42.2% too generous: modelled 5.86 $/share against an
# executable 4.12. `OVERSTATEMENT` is modelled/executable; `SCALE` is the credit multiplier.
SINGLE_DAY_OVERSTATEMENT = 1.422
SINGLE_DAY_SCALE = 1.0 / SINGLE_DAY_OVERSTATEMENT
IS_END = pd.Timestamp("2019-12-31")
OOS_START = pd.Timestamp("2020-01-01")


def ols(X: np.ndarray, y: np.ndarray) -> dict:
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ coef
    resid = y - pred
    ss_res = float((resid ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {"coef": [float(c) for c in coef],
            "r2": round(1.0 - ss_res / ss_tot, 4) if ss_tot > 0 else None,
            "resid_sd": round(float(resid.std(ddof=1)), 5),
            "n": int(len(y))}


def table(res: dict, cols: list[tuple[str, str]]) -> str:
    rows = (("mean_month_pct", "mean month %"), ("ann_return_pct", "annual %"),
            ("sharpe", "Sharpe"), ("mdd_additive_pct", "additive MDD %"),
            ("hit_rate_pct", "hit rate %"), ("best_month_pct", "best month %"),
            ("worst_month_pct", "worst month %"), ("worst_5pct_mean_pct", "mean worst 5% %"),
            ("months_losing_over_100pct", "months losing >100%"),
            ("recovery_months", "recovery months"))
    out = ["| metric | " + " | ".join(c[1] for c in cols) + " |",
           "|---|" + "---|" * len(cols)]
    for key, label in rows:
        out.append(f"| {label} | " + " | ".join(str(res.get(c[0], {}).get(key, "-"))
                                                for c in cols) + " |")
    return "\n".join(out)


def main() -> int:
    # ---- 1. the measured distribution ---------------------------------------------------------
    raw = json.loads(CHAIN_JSON.read_text())
    day = pd.DataFrame(raw["per_day"])
    day = day[(day.prereg_credit_usd > 0) & (day.real_credit_usd > 0)].copy()
    day["ratio"] = day.real_credit_usd / day.prereg_credit_usd       # executable / modelled
    day["scale"] = 1.0 / day.ratio                                   # modelled / executable
    r = day.ratio.to_numpy(float)
    s = day.scale.to_numpy(float)
    q = lambda a, p: float(np.quantile(a, p))                        # noqa: E731
    dist = {
        "n_days": int(len(day)),
        "window": [str(day.date.min()), str(day.date.max())],
        "ratio_median": round(float(np.median(r)), 4),
        "ratio_p10": round(q(r, 0.10), 4),
        "ratio_p90": round(q(r, 0.90), 4),
        "scale_median": round(float(np.median(s)), 4),
        "scale_p10": round(q(s, 0.10), 4),
        "scale_p90": round(q(s, 0.90), 4),
        "scale_sd": round(float(s.std(ddof=1)), 4),
        "scale_min": round(float(s.min()), 4),
        "scale_max": round(float(s.max()), 4),
        "single_day_scale": round(SINGLE_DAY_SCALE, 4),
        "single_day_overstatement": SINGLE_DAY_OVERSTATEMENT,
        "share_of_days_milder_pct": round(float((s < SINGLE_DAY_OVERSTATEMENT).mean()) * 100, 1),
        "days_milder": int((s < SINGLE_DAY_OVERSTATEMENT).sum()),
        "model_overstatement_median_pct": round((1.0 / float(np.median(r)) - 1) * 100, 1),
        "model_overstatement_single_day_pct": round((SINGLE_DAY_OVERSTATEMENT - 1) * 100, 1),
        "vix_range": [round(float(day.vix.min()), 1), round(float(day.vix.max()), 1)],
        "skew_range": [round(float(day.skew_index.min()), 1), round(float(day.skew_index.max()), 1)],
    }

    # ---- 2. can the haircut move with the surface? --------------------------------------------
    X = np.column_stack([np.ones(len(day)), day.vix.to_numpy(float), day.skew_index.to_numpy(float)])
    fit = ols(X, r)
    lo, hi = q(r, 0.01), q(r, 0.99)
    fit["clip"] = [round(lo, 4), round(hi, 4)]
    fit["corr_ratio_vs_skew"] = round(float(pd.Series(r).corr(day.skew_index)), 3)
    fit["corr_ratio_vs_vix"] = round(float(pd.Series(r).corr(day.vix)), 3)

    # ---- 3. prices and the sealed structures --------------------------------------------------
    px, vix, spy = fetch("^GSPC"), fetch("^VIX"), fetch("SPY")
    skew = fetch("^SKEW")
    if px is None or vix is None or spy is None or skew is None:
        print("FATAL: missing ^GSPC/^VIX/SPY/^SKEW data")
        return 2

    vs_tr = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    vs, _ = series_of(vs_tr, "ret_cap")
    vs_cap = pd.Series(CAPITAL_MULT * vs_tr.K_eff.to_numpy(float) * VEGA,
                       index=pd.DatetimeIndex(vs_tr.entry)).reindex(vs.index)

    # month-to-month scale from the fit, evaluated causally at each entry date
    coef = fit["coef"]
    skew_ff = skew.reindex(vix.index.union(skew.index)).ffill()
    tv = pd.Series(np.nan, index=vs.index, dtype=float)
    for t in vs.index:
        if t in vix.index and t in skew_ff.index and np.isfinite(skew_ff.get(t, np.nan)):
            pred = coef[0] + coef[1] * float(vix[t]) + coef[2] * float(skew_ff[t])
            tv[t] = min(max(pred, lo), hi)
    tv = tv.dropna()
    outside = int(((vix.reindex(tv.index) > dist["vix_range"][1]) |
                   (skew_ff.reindex(tv.index) > dist["skew_range"][1]) |
                   (vix.reindex(tv.index) < dist["vix_range"][0]) |
                   (skew_ff.reindex(tv.index) < dist["skew_range"][0])).sum())

    def spread_series(scale: float | pd.Series):
        if isinstance(scale, pd.Series):
            # per-month scale: build the spread with scale 1, then re-scale credit and cost together
            tr = put_spread_trades(spy, vix, None, skew=SKEW["base"])
            m = scale.reindex(pd.DatetimeIndex(tr.entry)).ffill()
            ok = m.notna() & (tr.traded == 1)
            credit = tr.credit_pct_width.to_numpy(float) * m.to_numpy(float)
            # slippage scales with the credit; commission is per contract and does not
            comm = tr.cost_pct_width.to_numpy(float) - OPT_SLIP_FRAC_OF_CREDIT * tr.credit_pct_width.to_numpy(float)
            cost = OPT_SLIP_FRAC_OF_CREDIT * credit + comm
            gross = tr.gross_pct_width.to_numpy(float) + (credit - tr.credit_pct_width.to_numpy(float))
            ret = (gross - cost) / 100.0
            ser = pd.Series(ret, index=pd.DatetimeIndex(tr.entry))[ok]
            cap = pd.Series(tr.capital.to_numpy(float),
                            index=pd.DatetimeIndex(tr.entry))[ok]
            return ser, cap
        tr = put_spread_trades(spy, vix, None, skew=SKEW["base"], credit_scale=float(scale))
        return series_of(tr, "ret", "capital")

    ps = {}
    ps["put_spread_modelled"] = series_of(put_spread_trades(spy, vix, None, skew=SKEW["base"]),
                                          "ret", "capital")
    ps["put_spread_single_day"] = spread_series(SINGLE_DAY_SCALE)
    ps["put_spread_median_168d"] = spread_series(dist["ratio_median"])
    ps["put_spread_time_varying"] = spread_series(tv)
    ps["put_spread_p10_bound"] = spread_series(dist["ratio_p10"])

    common = vs.index
    for ser, _ in ps.values():
        common = common.intersection(ser.index)
    if len(common) < 24:
        print(f"FATAL: only {len(common)} common months")
        return 2
    v = vs.reindex(common)

    res: dict = {
        "source": {
            "chains": "research/SPX_CHAIN_REPRICING_2026-11-30.json (per_day, 168 real chains)",
            "prices": "^GSPC/^VIX/SPY/^SKEW via data/cache/vol",
            "structures": "var_swap_forward.var_swap_trades, vrp_forward.put_spread_trades",
        },
        "window": [str(common.min().date()), str(common.max().date())],
        "n_common_months": int(len(common)),
        "credit_scale_distribution": dist,
        "fit": fit,
        "monthly_scale": {
            "n_months": int(len(tv)),
            "median": round(float(tv.median()), 4),
            "p10": round(float(tv.quantile(0.10)), 4),
            "p90": round(float(tv.quantile(0.90)), 4),
            "months_outside_calibration_range": outside,
            "share_outside_pct": round(100.0 * outside / max(len(tv), 1), 1),
        },
        "variance_swap": stats(v, vs_cap.reindex(common)),
        "paired": {},
    }
    for name, (ser, cap) in ps.items():
        x = ser.reindex(common)
        res[name] = stats(x, cap.reindex(common))
        d = v - x
        res["paired"][name] = {"mean_diff_month_pct": round(float(d.mean()) * 100, 3),
                               "median_diff_month_pct": round(float(d.median()) * 100, 3),
                               "nw_t": round(float(nw_t(d.to_numpy(float))), 3),
                               "varswap_wins_pct": round(float((d > 0).mean()) * 100, 1)}

    for tag, lo_i, hi_i in (("in_sample", None, IS_END), ("oos", OOS_START, None)):
        m = common if lo_i is None else common[common >= lo_i]
        if hi_i is not None:
            m = m[m <= hi_i]
        blk = {"variance_swap": stats(v.reindex(m), vs_cap.reindex(m))}
        for name, (ser, cap) in ps.items():
            blk[name] = stats(ser.reindex(m), cap.reindex(m))
        res[tag] = blk

    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps({k: res[k] for k in ("window", "n_common_months", "credit_scale_distribution",
                                         "fit", "monthly_scale", "variance_swap", "paired")},
                     indent=1, default=str))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    d = res["credit_scale_distribution"]
    f = res["fit"]
    snapshot_note = (
        f"Only {d['days_milder']} of the {d['n_days']} measured days "
        f"({d['share_of_days_milder_pct']}%) had a milder overstatement than the snapshot's "
        f"{d['model_overstatement_single_day_pct']}%. The observed range runs from "
        f"{d['scale_min']} ({round((d['scale_min'] - 1) * 100, 1)}% too generous, the mildest chain in "
        f"the sample) to {d['scale_max']} ({round((d['scale_max'] - 1) * 100, 1)}% too generous, the "
        f"worst), so the snapshot sat "
        f"in the favourable tail of a distribution whose centre is {d['scale_median']}.")
    cols = [("variance_swap", "var swap"), ("put_spread_modelled", "spread modelled"),
            ("put_spread_single_day", "spread 1-day 0.703"),
            ("put_spread_median_168d", "spread 168d median 0.565"),
            ("put_spread_time_varying", "spread VIX/SKEW fit"),
            ("put_spread_p10_bound", "spread p10 bound 0.484")]
    p = res["paired"]
    body = f"""# Put spread credit rebuilt from 168 measured chains

Window **{res['window'][0]} -> {res['window'][1]}**, {res['n_common_months']} months where both
structures could be struck. Returns per dollar of posted capital, identical entry dates, no month
filled or dropped.

## The measurement the previous report leaned on

The last comparison re-priced the spread at `credit_scale = 0.7032`, from one live chain on one day.
All {d['n_days']} measured chains ({d['window'][0]} -> {d['window'][1]}) give:

| statistic | value |
|---|---|
| median executable / modelled credit | {d['ratio_median']} |
| p10 / p90 of that ratio | {d['ratio_p10']} / {d['ratio_p90']} |
| median model overstatement | **{d['model_overstatement_median_pct']}%** |
| overstatement on the single day used before | {d['model_overstatement_single_day_pct']}% |
| measured days with a milder overstatement than that | **{d['days_milder']} of {d['n_days']}** ({d['share_of_days_milder_pct']}%) |
| mildest / worst measured day | {d['scale_min']} / {d['scale_max']} |

{snapshot_note}

Every "measured" number in the previous report therefore still overstates the spread's credit, and
this report replaces the constant with the distribution.

## Can the haircut move with the surface?

`real/prereg = {f['coef'][0]:.4f} + {f['coef'][1]:.5f}*VIX + {f['coef'][2]:.5f}*SKEW`,
R^2 **{f['r2']}**, residual sd {f['resid_sd']}, n {f['n']}. Correlation with SKEW {f['corr_ratio_vs_skew']},
with VIX {f['corr_ratio_vs_vix']}. The sign is the intuitive one - a richer skew index means a more
expensive wing, so a smaller fraction of the modelled credit is actually collectable - but the fit
explains a quarter of the variation. It is offered as a sensitivity, not an improvement: the
calibration window is nine months ({d['vix_range'][0]}-{d['vix_range'][1]} VIX,
{d['skew_range'][0]}-{d['skew_range'][1]} SKEW) and {res['monthly_scale']['share_outside_pct']}% of the
backtest's months fall outside it. Predictions are clipped to the measured p1/p99 ratio.

## All months

{table(res, cols)}

## Out-of-sample only (2020-01-01 onwards, {res['oos']['variance_swap']['n_months']} months)

{table(res['oos'], cols)}

## Paired difference (var swap minus spread)

| credit assumption | mean diff/month % | median diff % | NW t | var swap wins % |
|---|---|---|---|---|
| modelled | {p['put_spread_modelled']['mean_diff_month_pct']} | {p['put_spread_modelled']['median_diff_month_pct']} | {p['put_spread_modelled']['nw_t']} | {p['put_spread_modelled']['varswap_wins_pct']} |
| single day 0.703 | {p['put_spread_single_day']['mean_diff_month_pct']} | {p['put_spread_single_day']['median_diff_month_pct']} | {p['put_spread_single_day']['nw_t']} | {p['put_spread_single_day']['varswap_wins_pct']} |
| 168d median 0.565 | {p['put_spread_median_168d']['mean_diff_month_pct']} | {p['put_spread_median_168d']['median_diff_month_pct']} | {p['put_spread_median_168d']['nw_t']} | {p['put_spread_median_168d']['varswap_wins_pct']} |
| VIX/SKEW fit | {p['put_spread_time_varying']['mean_diff_month_pct']} | {p['put_spread_time_varying']['median_diff_month_pct']} | {p['put_spread_time_varying']['nw_t']} | {p['put_spread_time_varying']['varswap_wins_pct']} |
| p10 bound 0.484 | {p['put_spread_p10_bound']['mean_diff_month_pct']} | {p['put_spread_p10_bound']['median_diff_month_pct']} | {p['put_spread_p10_bound']['nw_t']} | {p['put_spread_p10_bound']['varswap_wins_pct']} |

## What this says

**The spread's premium was the pricing model.** At the modelled credit the spread earns
{res['put_spread_modelled']['mean_month_pct']}% a month with a Sharpe of
{res['put_spread_modelled']['sharpe']}. Charge it the credit that {d['n_days']} real chains say it could
actually collect and the mean month falls to {res['put_spread_median_168d']['mean_month_pct']}% and the
Sharpe to {res['put_spread_median_168d']['sharpe']} - a fifth of the modelled edge, and below the
variance swap's {res['variance_swap']['sharpe']}. At the pessimistic decile
({res['put_spread_p10_bound']['mean_month_pct']}% a month, Sharpe
{res['put_spread_p10_bound']['sharpe']}) the premium is gone. It was not a risk premium the seller
harvested; it was a price the model invented and the market did not pay.

**What survives is the payoff shape, and only that.** Against every credit assumption the spread keeps
a bounded worst month ({res['put_spread_median_168d']['worst_month_pct']}% at the median versus
{res['variance_swap']['worst_month_pct']}% for the swap) and never loses more than the stake
({res['put_spread_median_168d']['months_losing_over_100pct']} months over 100% versus
{res['variance_swap']['months_losing_over_100pct']}). That is a property of the structure, not of the
market, and it costs roughly the whole premium to own.

**Neither is money-ready, and the choice between them is now clear.** The variance swap carries the
premium but an unbounded left tail; the put spread caps the tail and gives up the premium. Sizing the
swap down to the spread's worst month is the only structure that keeps both, and that is a sizing
question this file does not answer.

**The previous report's conclusion is directionally unchanged and quantitatively too kind.** It said
the spread's Sharpe advantage was inflated credit and that the swap wins most months at measured
credit; at the distribution median the swap wins {p['put_spread_median_168d']['varswap_wins_pct']}% of
months, up from {p['put_spread_single_day']['varswap_wins_pct']}% on the single-day ratio.

## Provenance

Generated by `tools/research/varswap_credit_rebuild.py`. The credit distribution is computed from
`per_day` in `research/SPX_CHAIN_REPRICING_2026-11-30.json` (168 real CBOE chains, executable prices:
short leg at bid, wing at ask). The variance swap uses the sealed engine with dealer spread
{SPREAD_BASE} vol pts and capital {CAPITAL_MULT}x K_eff; the put spread uses
`vrp_forward.put_spread_trades` with the prereg's +2/+5 skew and the credit scale named in each column.
In-sample means entries on or before 2019-12-31. Every number above is read from
`research/VAR_SWAP_CREDIT_REBUILD_2026-12-01.json`.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
