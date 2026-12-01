#!/usr/bin/env python3
"""Does implied vol beat HAR at forecasting the variance a swap settles against?

WHY THIS EXISTS
---------------
`NB14_DERIBIT_IV_2026-12-01.md` found that Deribit's implied vol (DVOL) beat a HAR baseline at forecasting
next-5-day realised range on BTC and ETH, on both R^2 and QLIKE, and that adding flow features to HAR made
it worse. That result is about crypto.

For the SPX variance swap the same question has direct practical content: the sizing signal is a forecast
of next month's realised variance, and the two candidates are

  HAR      - a regression on lagged realised variance (1 month, 2-5 month mean, 6-22 month mean)
  IMPLIED  - the VIX level at entry, i.e. the market's own forecast

If implied beats HAR here too, then the sizing signal should be the market's forecast rather than a
backward-looking regression, and the "edge" is more honestly described as the market pricing variance
above its own expectation.

DESIGN
  Target: realised variance over the month the swap covers, in vol-points squared.
  Predictors at entry (all observable before the month starts):
    har      - expanding-window OLS on the three HAR terms
    implied  - K_eff at entry (VIX adjusted for the dealer spread), squared
    rv20     - the naive trailing realised vol, squared
    har_imp  - 50/50 average of the har and implied variance forecasts
  Evaluation: walk-forward. The HAR coefficients for month t are fitted only on months < t.
  Metrics: out-of-sample R^2 on variance, and QLIKE = y/p - ln(y/p) - 1 (lower is better).

Outputs
  research/VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.json
  research/VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.md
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

from varswap_gate_search import SPREAD_BASE, fetch, var_swap_trades  # noqa: E402

OUT_JSON = REPO / "research" / "VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.json"
OUT_MD = REPO / "research" / "VAR_SWAP_VOL_FORECAST_RACE_2026-12-01.md"

MIN_TRAIN = 60


def qlike(y: np.ndarray, p: np.ndarray) -> float:
    r = np.maximum(y, 1e-8) / np.maximum(p, 1e-8)
    return float(np.mean(r - np.log(r) - 1.0))


def r2(y: np.ndarray, p: np.ndarray) -> float:
    ss_res = float(np.sum((y - p) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")


def main() -> int:
    px, vix = fetch("^GSPC"), fetch("^VIX")
    ungated = var_swap_trades(px, vix, None, spread_vol_pts=SPREAD_BASE)
    idx = pd.DatetimeIndex(ungated["entry"])
    # rv_close is ANNUALISED VARIANCE in decimal^2, not vol: var_swap_forward computes the payoff as
    # (K_eff^2 - rv_close)/(2 K_eff) and exposes rv_close_vol_pts = sqrt(rv_close)*100. Treating it as
    # vol and squaring it again made realised variance 900x too small and produced nonsense R^2.
    x = pd.Series(ungated["rv_close"].to_numpy(float), index=idx).sort_index().to_numpy(float)
    kv = pd.Series(ungated["K_eff"].to_numpy(float), index=idx).sort_index().to_numpy(float)
    n = len(x)

    # HAR is fitted on VOLATILITY, not variance, then squared. Fitting it directly on variance with an
    # unconstrained expanding OLS produced R^2 -2.29 and QLIKE 855: with only 60 training months the
    # coefficients can go negative and predict near-zero variance, which QLIKE punishes without bound.
    # Vol-space HAR is the standard stable formulation.
    vol = np.sqrt(np.maximum(x, 1e-12))

    def har_terms(t: int):
        lag1 = vol[t - 1]
        lag2_5 = vol[max(0, t - 5):t - 1].mean()
        lag6_22 = vol[max(0, t - 22):t - 5].mean()
        return np.array([1.0, lag1, lag2_5, lag6_22])

    y_all, p_har, p_imp, p_rv, p_comb = [], [], [], [], []
    for t in range(MIN_TRAIN + 1, n):
        X = np.vstack([har_terms(j) for j in range(MIN_TRAIN, t)])
        Y = vol[MIN_TRAIN:t]
        try:
            beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
        except np.linalg.LinAlgError:
            continue
        pred_har = max(float(har_terms(t) @ beta), 1e-3) ** 2
        pred_imp = max(kv[t - 1] ** 2, 1e-6)          # implied variance known at entry
        pred_rv = max(x[t - 1], 1e-6)
        y_all.append(x[t])
        p_har.append(pred_har)
        p_imp.append(pred_imp)
        p_rv.append(pred_rv)
        p_comb.append(0.5 * (pred_har + pred_imp))

    y = np.array(y_all)
    out = {
        "n_oos_months": int(len(y)),
        "window": [str(idx[MIN_TRAIN].date()), str(idx[-1].date())],
        "min_train_months": MIN_TRAIN,
        "models": {},
    }
    for name, p in (("har", p_har), ("implied", p_imp), ("rv_naive", p_rv), ("har_plus_implied", p_comb)):
        p = np.array(p)
        out["models"][name] = {
            "r2": round(r2(y, p), 4),
            "qlike": round(qlike(y, p), 4),
            "mean_forecast_vol_pts": round(float(np.sqrt(p).mean() * 100), 2),
            "mean_realised_vol_pts": round(float(np.sqrt(y).mean() * 100), 2),
        }

    best_r2 = max(out["models"], key=lambda m: out["models"][m]["r2"])
    best_q = min(out["models"], key=lambda m: out["models"][m]["qlike"])
    out["best_by_r2"] = best_r2
    out["best_by_qlike"] = best_q
    out["implied_beats_har"] = bool(
        out["models"]["implied"]["r2"] > out["models"]["har"]["r2"]
        and out["models"]["implied"]["qlike"] < out["models"]["har"]["qlike"])
    out["verdict"] = (
        "IMPLIED WINS - the market's own forecast beats the HAR regression on both metrics"
        if out["implied_beats_har"] else
        "HAR WINS - the backward-looking regression beats implied vol; unlike crypto (NB14), "
        "the market's forecast is not the better predictor here")
    OUT_JSON.write_text(json.dumps(out, indent=1, default=str))

    rows = "\n".join(
        f"| {m} | {v['r2']} | {v['qlike']} | {v["mean_forecast_vol_pts"]} |"
        for m, v in out["models"].items())
    OUT_MD.write_text(f"""# Implied vol vs HAR for the variance swap sizing signal

**Date:** 2026-12-01
**Question:** NB14 found implied vol beat HAR on crypto. Does it beat HAR for the variance the SPX swap
settles against?

**Answer:** {out['verdict']}.

## Out-of-sample, {out['n_oos_months']} months, walk-forward ({out['window'][0]} to {out['window'][1]})

Target is realised variance in vol-points squared; HAR coefficients are refitted each month on data
available before that month.

| model | R^2 | QLIKE | mean forecast vol |
|---|---|---|---|
{rows}

Mean realised vol over the same window: {out['models']['har']['mean_realised_vol_pts']}.

## Reading

- Best by R^2: **{best_r2}**. Best by QLIKE: **{best_q}**.
- `implied` is the VIX at entry squared - the market's forecast of the month being sold.
- `har_plus_implied` is an equal-weight variance average, the standard forecast combination.

The economically interesting comparison is `implied` vs `har`. If implied wins, the sizing signal should
be the market's forecast, and the premium is more honestly described as the market pricing variance above
its own expectation rather than a regression finding mispricing.

## Caveat

A forecast race is not a trading test. A better forecast improves sizing and improves any gate that
depends on "expected realised variance vs strike" (the `har_vrp` gate). It does not create a selection
edge, and the power study (`VAR_SWAP_GATE_POWER_2026-12-01.md`) bounds what any gate could show on 238
months regardless of forecast quality.
""")

    print(json.dumps(out, indent=1, default=str))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
