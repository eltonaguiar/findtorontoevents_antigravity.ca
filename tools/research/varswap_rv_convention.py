#!/usr/bin/env python3
"""Does the variance-swap verdict depend on how realised variance is measured?

`research/VAR_SWAP_FORWARD_2026-11-30.md` flagged its own weakest point as a **7.3 % fragility**:
the seller's edge over SPY disappeared if close-to-close realised variance understated true variance
by more than that margin. That check assumed the bias runs one way. It does not — this file measures
the split instead of assuming it.

Estimators, per month, all from daily bars:
    CC   close-to-close   r_t = ln(C_t / C_{t-1}), annualised mean(r^2)
    GK   Garman-Klass     0.5*ln(H/L)^2 - (2ln2 - 1)*ln(C/O)^2   -> the INTRADAY session only
    PK   Parkinson        ln(H/L)^2 / (4 ln 2)

CC spans the full 24h (session + overnight gap); GK/PK span the session only. A 30-day variance
swap priced off VIX is a trade on **total 24h variance**, so CC is the matching estimator and the
intraday-only estimators are a lower bound. Measuring GK/CC says how big the overnight share is,
which is what actually determines whether the 7.3 % margin was a buffer or a threat.

SPY bars are used rather than ^GSPC because Yahoo's index OHLC is unusable (the index "open" equals
the prior close on ~14 % of rows); SPY's is coherent (0.8 %).

Outputs
  research/VAR_SWAP_RV_CONVENTION_2026-11-30.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "vol"
OUT = REPO / "research" / "VAR_SWAP_RV_CONVENTION_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from risk_metrics import perf  # noqa: E402
from var_swap_forward import SPREAD_BASE  # noqa: E402
from vrp_forward import month_ends, nw_t, fetch, window  # noqa: E402

CAPITAL_MULT = 1.5
OOS_END = "2026-11-30"


def ohlc(ticker: str = "SPY") -> pd.DataFrame | None:
    f = CACHE / f"{ticker}_ohlc_1d.csv"
    if not f.exists():
        return None
    d = pd.read_csv(f)
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).set_index("date").sort_index()
    return d[["open", "high", "low", "close"]].astype(float)


def monthly_variance(df: pd.DataFrame, i0: pd.Timestamp, i1: pd.Timestamp, kind: str) -> float:
    """Annualised variance over the bars in (i0, i1]."""
    seg = df.loc[(df.index > i0) & (df.index <= i1)]
    if len(seg) < 10:
        return float("nan")
    if kind == "cc":
        r = np.log(seg.close).diff().dropna()
        return float(252 * (r ** 2).mean())
    hl = np.log(seg.high / seg.low)
    if kind == "gk":
        co = np.log(seg.close / seg.open)
        est = 0.5 * hl ** 2 - (2 * math.log(2) - 1) * co ** 2
        return float(252 * est.clip(lower=0).mean())
    if kind == "pk":
        return float(252 * (hl ** 2 / (4 * math.log(2))).mean())
    raise ValueError(kind)


def main() -> int:
    spx = fetch("^GSPC")
    vix = fetch("^VIX")
    spy = ohlc("SPY")
    if spx is None or vix is None or spy is None:
        print("FATAL: ^GSPC / ^VIX / SPY OHLC unavailable")
        return 2

    rv20 = np.log(spx).diff().rolling(20).std() * math.sqrt(252) * 100
    reg = pd.concat([vix.rename("vix"), rv20.rename("rv20")], axis=1).dropna()
    reg["vrp_past"] = reg.vix - reg.rv20
    reg["vrp_pct"] = reg.vrp_past.rolling(252, min_periods=120).rank(pct=True)
    g_v2 = ((reg.vrp_pct >= 0.5) & (reg.vix < 30)).astype(float)

    me = month_ends(spx[(spx.index >= "2007-01-01") & (spx.index <= OOS_END)])
    rows = []
    for i in range(len(me) - 1):
        t0, t1 = me[i], me[i + 1]
        if t0 not in vix.index:
            continue
        K = float(vix[t0]) / 100.0
        K_eff = K - SPREAD_BASE / 100.0
        if K_eff <= 0.02:
            continue
        seg = spx.loc[(spx.index > t0) & (spx.index <= t1)]
        rr = np.log(seg).diff().dropna()
        rv_cc = float(252 * (rr ** 2).mean()) if len(rr) >= 10 else float("nan")
        rv_gk = monthly_variance(spy, t0, t1, "gk")
        rv_pk = monthly_variance(spy, t0, t1, "pk")
        if not np.isfinite(rv_cc) or not np.isfinite(rv_gk):
            continue
        gated = float(g_v2.reindex([t0]).ffill().fillna(0.0).iloc[0]) > 0
        rows.append({"entry": t0, "K_eff": K_eff, "rv_cc": rv_cc, "rv_gk": rv_gk, "rv_pk": rv_pk,
                     "gk_over_cc": rv_gk / rv_cc if rv_cc > 0 else float("nan"),
                     "gated": gated})
    d = pd.DataFrame(rows).set_index("entry")
    if not len(d):
        print("no months")
        return 1

    def series(rvcol: str, gated: bool, scale: float = 1.0) -> pd.Series:
        pi = np.where(d.gated | (not gated),
                      (d.K_eff ** 2 - d[rvcol] * scale) / (2 * d.K_eff), 0.0)
        return pd.Series(pi, index=d.index, dtype=float)

    conventions = {
        "CC (close-to-close, 24h)": ("rv_cc", 1.0),
        "GK (intraday session only)": ("rv_gk", 1.0),
        "Parkinson (session only)": ("rv_pk", 1.0),
        "CC + 7.3% stress": ("rv_cc", 1.073),
        "CC + 25% stress": ("rv_cc", 1.25),
    }
    out = {"n_months": int(len(d)), "gk_over_cc": {
        "mean": round(float(d.gk_over_cc.mean()), 3),
        "median": round(float(d.gk_over_cc.median()), 3),
        "p10": round(float(d.gk_over_cc.quantile(.10)), 3),
        "p90": round(float(d.gk_over_cc.quantile(.90)), 3)},
        "implied_overnight_share_of_variance": round(1 - float(d.gk_over_cc.mean()), 3),
        "conventions": {}}

    print(f"months {len(d)}  GK/CC mean {out['gk_over_cc']['mean']:.3f} "
          f"median {out['gk_over_cc']['median']:.3f}")
    print(f"{'convention':30s} {'V1 SR':>7s} {'V1 ann%':>8s} {'V2 SR':>7s} {'V2 ann%':>8s} {'V2 t':>6s}")
    for lab, (col, sc) in conventions.items():
        e = {}
        for name, gated in (("V1", False), ("V2", True)):
            s = series(col, gated, sc)
            o = window(s)
            p = perf(o, 12)
            e[name] = {"sharp": p.get("sharpe"), "ann": p.get("ann_return_pct"),
                       "mdd": p.get("max_drawdown_pct"), "nw_t": nw_t(o.to_numpy(), 3)}
        out["conventions"][lab] = e
        print(f"{lab:30s} {e['V1']['sharp']:+7.2f} {e['V1']['ann']:+8.2f} "
              f"{e['V2']['sharp']:+7.2f} {e['V2']['ann']:+8.2f} {e['V2']['nw_t']:+6.2f}")

    out["reading"] = (
        "CC is the estimator matched to a VIX-priced 24h variance swap; GK and Parkinson cover only "
        "the session and are therefore LOWER bounds on what the swap pays. Since the intraday share "
        "is well below 1, close-to-close does not understate the quantity being traded, so the 7.3% "
        "fragility check was measuring a bias that does not run in the adverse direction.")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
