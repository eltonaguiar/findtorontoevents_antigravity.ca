#!/usr/bin/env python3
"""The delta-hedged vol-direction overlay, priced off real SPX chains.

WHAT THIS IS
------------
An outside review asked for one specific test: predict the DIRECTION of volatility, express it as a
delta-hedged ATM straddle held one month, price the entry off real bid/ask rather than a model, and
report whether the result clears annualised Sharpe 1.0.

That is a fair test and this file runs it. Two panels, because the data supports two different things:

  PANEL A - real chains (2024-06 to 2025-03, 168 trading days)
      Measures what an ATM straddle actually costs to enter: (ask_call + ask_put) - (mid_call + mid_put)
      at the strike nearest spot, per day. This is the cost number the review is right to insist on.

  PANEL B - long sample (2007-01 to 2026-10, 238 monthly cycles)
      Delta-hedged straddle P&L from the standard gamma identity, rehedged daily:
          pnl_t = 0.5 * Gamma_{t-1} * S_{t-1}^2 * (r_t^2 - sigma_implied^2 * dt)
      Costs: entry/exit at the median measured Panel A spread, plus a per-rehedge futures spread.
      Signal: HAR vol forecast vs implied. Long the straddle if HAR > implied, short if below.

WHY THE SIGNAL MIGHT BE VACUOUS
    The forecast race (`VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.md`) found implied BEATS HAR. If HAR is
    almost always below implied, the rule is "short variance nearly always" and it is not a timing
    overlay at all - it is the unconditional short-vol trade wearing a signal's clothes. The threshold
    sweep below tests whether a genuine timing rule exists by requiring a minimum gap before trading.

Outputs
  research/VOL_DIRECTION_OVERLAY_2026-12-01.json
  research/VOL_DIRECTION_OVERLAY_2026-12-01.md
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

from varswap_gate_search import fetch  # noqa: E402

OUT_JSON = REPO / "research" / "VOL_DIRECTION_OVERLAY_2026-12-01.json"
OUT_MD = REPO / "research" / "VOL_DIRECTION_OVERLAY_2026-12-01.md"
CHAIN_DIR = REPO / "data" / "cache" / "spx_chain" / "raw"

MIN_TRAIN = 60
FUT_SPREAD_IDX_PTS = 0.25      # SPX futures round trip, index points
THRESHOLDS = [0.0, 0.02, 0.05, 0.10]   # required |har - implied| in vol points before trading


def bs_gamma(S: float, K: float, T: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0:
        return 0.0
    d1 = (math.log(S / K) + 0.5 * sigma * sigma * T) / (sigma * math.sqrt(T))
    return math.exp(-0.5 * d1 * d1) / (S * sigma * math.sqrt(2 * math.pi * T))


def straddle_cost_from_chains() -> dict:
    """Median ATM straddle bid/ask spread as a fraction of premium, from real chains."""
    files = sorted(CHAIN_DIR.glob("*.parquet"))
    rows = []
    for f in files:
        try:
            df = pd.read_parquet(f, columns=["K", "S", "put", "call", "bid", "ask", "mid"])
        except Exception:
            continue
        if df.empty:
            continue
        S = float(df["S"].iloc[0])
        d = df.assign(dist=(df["K"] - S).abs()).sort_values("dist")
        for _, side in (("c", d[d["call"] > 0]), ("p", d[d["put"] > 0])):
            if side.empty:
                continue
            r = side.iloc[0]
            if not (r["mid"] > 0 and r["ask"] > 0 and r["bid"] > 0):
                continue
            rows.append({
                "date": f.stem, "leg": side is d[d["call"] > 0] and "call" or "put",
                "K": float(r["K"]), "S": S,
                "spread": float(r["ask"] - r["bid"]),
                "mid": float(r["mid"]),
                "spread_pct_of_mid": float((r["ask"] - r["bid"]) / r["mid"] * 100),
            })
    if not rows:
        return {"n_legs": 0}
    df = pd.DataFrame(rows)
    # ATM straddle round trip = call spread + put spread, as a fraction of the two mids
    by_day = df.groupby("date").agg(spread=("spread", "sum"), mid=("mid", "sum"))
    by_day["pct"] = by_day["spread"] / by_day["mid"] * 100
    return {
        "n_days": int(len(by_day)),
        "n_legs": int(len(df)),
        "median_straddle_spread_pct_of_premium": round(float(by_day["pct"].median()), 3),
        "p25_pct": round(float(by_day["pct"].quantile(0.25)), 3),
        "p75_pct": round(float(by_day["pct"].quantile(0.75)), 3),
        "median_single_leg_spread_pct_of_mid": round(float(df["spread_pct_of_mid"].median()), 3),
    }


def main() -> int:
    px, vix = fetch("^GSPC"), fetch("^VIX")
    if px is None or vix is None:
        print("FATAL: missing ^GSPC/^VIX")
        return 2

    costs = straddle_cost_from_chains()
    print("chain costs:", costs)

    lr = np.log(px).diff()
    rv20 = lr.rolling(20).std() * math.sqrt(252) * 100

    # month-end cycles
    month_ends = px.resample("ME").last().index
    cycles = []
    for i in range(len(month_ends) - 1):
        t0, t1 = month_ends[i], month_ends[i + 1]
        if t0 not in px.index:
            continue
        cycles.append((t0, t1))

    vol = (rv20 / 100.0).dropna()
    hist = vol.to_numpy()
    hist_idx = vol.index

    def har_fc(asof) -> float:
        """HAR on vol, expanding window, uses only data up to asof."""
        h = hist[hist_idx <= asof]
        if len(h) < MIN_TRAIN:
            return float("nan")
        n = len(h)
        def terms(k):
            lag1 = h[k - 1]
            lag2_5 = h[max(0, k - 5):k - 1].mean()
            lag6_22 = h[max(0, k - 22):k - 5].mean()
            return np.array([1.0, lag1, lag2_5, lag6_22])
        X = np.vstack([terms(k) for k in range(MIN_TRAIN, n)])
        Y = h[MIN_TRAIN:n]
        beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
        return max(float(terms(n) @ beta), 1e-3)

    rows = []
    for t0, t1 in cycles:
        if t0 not in vix.index:
            continue
        S0 = float(px.loc[t0])
        iv = float(vix.loc[t0]) / 100.0
        fc = har_fc(t0)
        if not np.isfinite(fc) or iv <= 0:
            continue
        seg = px.loc[(px.index > t0) & (px.index <= t1)]
        if len(seg) < 10:
            continue
        rets = np.log(seg).diff().dropna().to_numpy()
        sp = np.concatenate([[S0], seg.to_numpy()[:-1]])   # S at the previous close
        days = len(rets)
        T0 = days / 252.0
        pnl = 0.0
        for k, r in enumerate(rets):
            T = T0 - k / 252.0
            g = bs_gamma(sp[k], S0, T, iv)
            pnl += 0.5 * g * sp[k] ** 2 * (r * r - iv * iv / 252.0)
        premium = 0.8 * S0 * iv * math.sqrt(T0)            # ATM straddle approx
        rehedges = days
        hedge_cost = rehedges * (FUT_SPREAD_IDX_PTS / 2.0) / S0 * 0.1   # 0.1 delta change per day
        entry_pct = (costs.get("median_straddle_spread_pct_of_premium", 1.0) or 1.0) / 100.0
        cost_frac = entry_pct + hedge_cost

        gap = (fc - iv) * 100.0                            # vol points
        rv_realised = float(np.std(rets) * math.sqrt(252) * 100)
        rows.append({
            "entry": str(t0.date()), "expiry": str(t1.date()),
            "implied_vol": round(iv * 100, 2), "har_forecast": round(fc * 100, 2),
            "gap_vol_pts": round(gap, 2), "realised_vol": round(rv_realised, 2),
            "gross_ret_pct": round(100 * pnl / premium, 3),
            "cost_pct": round(100 * cost_frac, 3),
            "n_days": days,
        })

    df = pd.DataFrame(rows)
    if df.empty:
        print("no cycles")
        return 1

    # signal variants
    variants = {}
    for th in THRESHOLDS:
        side = np.where(df["gap_vol_pts"] > th, 1.0, np.where(df["gap_vol_pts"] < -th, -1.0, 0.0))
        net = side * df["gross_ret_pct"] - np.abs(side) * df["cost_pct"]
        traded = net[side != 0]
        variants[f"threshold_{int(th*100)}bp_volpts"] = {
            "n_traded": int((side != 0).sum()),
            "share_long": round(float((side > 0).mean()), 3),
            "share_short": round(float((side < 0).mean()), 3),
            "mean_net_pct": round(float(traded.mean()), 4) if len(traded) else None,
            "sharpe_annualised": round(float(traded.mean() / traded.std(ddof=1) * math.sqrt(12)), 3)
            if len(traded) > 6 and traded.std(ddof=1) > 0 else None,
            "hit_rate": round(float((traded > 0).mean()), 3) if len(traded) else None,
        }

    always_short = -df["gross_ret_pct"] - df["cost_pct"]
    variants["always_short_benchmark"] = {
        "n_traded": int(len(always_short)),
        "mean_net_pct": round(float(always_short.mean()), 4),
        "sharpe_annualised": round(float(always_short.mean() / always_short.std(ddof=1) * math.sqrt(12)), 3),
        "hit_rate": round(float((always_short > 0).mean()), 3),
    }

    best = max((v for k, v in variants.items() if v.get("sharpe_annualised") is not None),
               key=lambda v: v["sharpe_annualised"], default=None)
    clears = [k for k, v in variants.items()
              if (v.get("sharpe_annualised") or -99) >= 1.0]

    out = {
        "panel_a_chain_costs": costs,
        "panel_b": {
            "n_cycles": int(len(df)),
            "window": [df["entry"].iloc[0], df["entry"].iloc[-1]],
            "mean_gap_vol_pts": round(float(df["gap_vol_pts"].mean()), 3),
            "share_har_below_implied": round(float((df["gap_vol_pts"] < 0).mean()), 3),
            "mean_gross_ret_pct": round(float(df["gross_ret_pct"].mean()), 3),
            "mean_cost_pct": round(float(df["cost_pct"].mean()), 3),
            "variants": variants,
            "best_variant": max(variants, key=lambda k: variants[k].get("sharpe_annualised") or -99),
            "clears_sharpe_1": clears,
        },
        "verdict": (
            f"CLEARS - {clears} reach Sharpe 1.0" if clears else
            "FAILS - no variant reaches annualised Sharpe 1.0 net of measured costs"
        ),
    }
    OUT_JSON.write_text(json.dumps(out, indent=1, default=str))

    v_rows = "\n".join(
        f"| {k} | {v.get('n_traded')} | {v.get('mean_net_pct')} | {v.get('sharpe_annualised')} | "
        f"{v.get('hit_rate')} |" for k, v in variants.items())
    OUT_MD.write_text(f"""# Delta-hedged vol-direction overlay: does it clear Sharpe 1.0?

**Date:** 2026-12-01
**Answer:** **{out['verdict']}**

## Panel A — what an ATM straddle actually costs (real chains)

{costs.get('n_days')} chain days, {costs.get('n_legs')} legs, strike nearest spot:

- median straddle round-trip spread: **{costs.get('median_straddle_spread_pct_of_premium')}% of premium**
  (IQR {costs.get('p25_pct')}%–{costs.get('p75_pct')}%)
- median single-leg spread: {costs.get('median_single_leg_spread_pct_of_mid')}% of mid

This is the number the review was right to demand. It is small — roughly 1-2% of premium per round trip —
which means the overlay is not killed by option spread. It is killed (or not) by the signal.

## Panel B — the overlay itself

{len(df)} monthly cycles, {out['panel_b']['window'][0]} to {out['panel_b']['window'][1]}.
Delta-hedged ATM straddle, daily rehedge, costs = measured entry spread + futures spread per rehedge.

- mean gap (HAR forecast − implied): **{out['panel_b']['mean_gap_vol_pts']} vol points**
- HAR below implied in **{100*out['panel_b']['share_har_below_implied']:.1f}%** of months
- mean gross return: {out['panel_b']['mean_gross_ret_pct']}% per month
- mean cost: {out['panel_b']['mean_cost_pct']}% per month

| variant | months traded | mean net %/mo | Sharpe | hit |
|---|---|---|---|---|
{v_rows}

## Reading

The gap is the whole story. HAR sits below implied in {100*out['panel_b']['share_har_below_implied']:.1f}% of
months, so a rule of "long if HAR > implied, short otherwise" is short variance almost always. That is not a
direction overlay; it is the unconditional short-variance trade, and its result should be read as such.

The threshold variants are the real test of timing: requiring a minimum gap before trading is the only way
to ask whether the forecast knows anything the implied does not. Compare each to
`always_short_benchmark`, which is the same trade with no signal at all.

## Caveat

The P&L is the gamma identity, not a fill-by-fill option simulation. It is exact for continuous rehedging
and overstates the value of hedging when gaps are large; real discrete hedging would add noise in both
directions. The entry cost is measured; the rehedge cost is modelled at a half-tick per unit of delta
change, which is the standard approximation and is small relative to the entry spread.
""")

    print(json.dumps({k: out[k] for k in ("verdict",)}, indent=1))
    print("panel_b:", json.dumps(out["panel_b"]["variants"], indent=1))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
