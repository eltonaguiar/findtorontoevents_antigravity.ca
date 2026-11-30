#!/usr/bin/env python3
"""Re-price the C5/C6 put spread with REAL wings instead of an assumed +2/+5 vol skew.

WHY THIS EXISTS
---------------
`research/VRP_FORWARD_2026-11-30.md` refuted the put spread only after calibrating its credit to a
single day's live chain (credit x 0.740). The standing objection was that the 2007-2026 backtest
priced the 2-sigma wing off a guessed +5 vol point skew, so the whole result rested on a number
nobody had measured. This file replaces the guess with measurement.

DATA (both free, both sourced here)
-----------------------------------
  A. REAL SPX chains   gar-c/OptionData, a Hive-partitioned CBOE scrape: 168 snapshot days,
     2024-06-03 -> 2025-03-13, per-strike bid/ask/iv/delta, chains down to 0.50 x forward.
     This is the ground truth: 168 days x ~80 strikes of actual quotes.
  B. ^SKEW (CBOE Skew Index, 1990->2026) and ^VIX, both free via yfinance.

WHAT IT DOES
------------
  Part A  measure the real 0.75-sigma and 2-sigma put IVs on all 168 days, and the real credit
          the C5 structure would have collected at those quotes. Compare with the model.
  Part B  fit the measured skew as a function of (VIX, SKEW) so it can be carried back to years
          with no chain available. Report R^2 and residual sd, so the extrapolation is bounded
          rather than asserted.
  Part C  re-price C5/C6 monthly across 2007-2026 with that time-varying measured skew, and re-run
          the sealed gate.

HONESTY NOTE, STATED UP FRONT
-----------------------------
Part C is NOT a real-chain backtest for 2007-2026; free real chains for those years do not exist.
It is a backtest with a skew surface *calibrated on real quotes* and carried back by SKEW. The
residual sd from Part B is the error bar on every number in Part C, and the report says so.

Outputs
  research/SPX_CHAIN_REPRICING_2026-11-30.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "spx_chain"
OUT = REPO / "research" / "SPX_CHAIN_REPRICING_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))

from risk_metrics import perf  # noqa: E402
from vrp_forward import (  # noqa: E402
    OPT_COMM_PER_CONTRACT, OPT_CONTRACTS_LEGS, OPT_SLIP_FRAC_OF_CREDIT,
    bs_put, dsr, fetch, month_ends, nw_t, window, window_is,
)

IS_END = "2019-12-31"
OOS_START = "2020-01-01"
OOS_END = "2026-11-30"
SKEW_BASE = (0.020, 0.050)          # the prereg's guess, for the comparison


# --------------------------------------------------------------------------------------------
# Part A: read the real chains
# --------------------------------------------------------------------------------------------
def load_chain(day: str) -> pd.DataFrame | None:
    f = CACHE / "raw" / f"{day}.parquet"
    if not f.exists():
        return None
    import pyarrow.parquet as pq
    d = pq.read_table(f).to_pandas()
    p = d[d.option == "put"].copy()
    if len(p) < 20:
        return None
    p = p[(p.iv > 0.01) & (p.iv < 3.0) & (p.K > 0)]
    return p if len(p) >= 10 else None


def smile_fit(p: pd.DataFrame, fwd: float) -> dict | None:
    """Quadratic in log-moneyness on the put wing: iv(m) = a + b*m + c*m^2, m = log(K/F)."""
    w = p[(p.K > 0.80 * fwd) & (p.K < 1.02 * fwd)].copy()
    if len(w) < 12:
        return None
    m = np.log(w.K.to_numpy(dtype=float) / fwd)
    y = w.iv.to_numpy(dtype=float)
    A = np.column_stack([np.ones_like(m), m, m ** 2])
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = float(np.sqrt(np.mean((y - A @ coef) ** 2)))
    return {"a": float(coef[0]), "b": float(coef[1]), "c": float(coef[2]),
            "rms_vol_pts": resid * 100, "n": int(len(w))}


def snap(p: pd.DataFrame, K: float) -> pd.Series | None:
    """Nearest listed strike with a live quote."""
    q = p[(p.bid > 0) | (p.ask > 0)]
    if not len(q):
        return None
    i = int((q.K - K).abs().idxmin())
    return q.loc[i]


def day_metrics(day: str, vix: float, skew_idx: float) -> dict | None:
    p = load_chain(day)
    if p is None:
        return None
    S = float(p.S.iloc[0])
    fwd = float(p.f.iloc[0]) if np.isfinite(float(p.f.iloc[0])) else S
    dte = float(p.dte.iloc[0])
    T = max(dte, 1.0) / 365.0
    s = vix / 100.0

    atm_row = snap(p, fwd)
    if atm_row is None:
        return None
    atm_iv = float(atm_row.iv)

    # the C5 strike rule, exactly as the parent engine builds it
    K1 = S * math.exp(-0.5 * s ** 2 * T - 0.75 * s * math.sqrt(T))
    K2 = S * math.exp(-0.5 * s ** 2 * T - 2.00 * s * math.sqrt(T))
    r1, r2 = snap(p, K1), snap(p, K2)
    if r1 is None or r2 is None:
        return None
    if r1.bid <= 0 or r2.ask <= 0:
        return None
    real_credit = float(r1.bid) - float(r2.ask)
    width = float(r1.K) - float(r2.K)
    if width <= 0 or real_credit <= 0:
        return None

    # what the model would have said, same strikes, same T
    flat = bs_put(S, r1.K, T, s) - bs_put(S, r2.K, T, s)
    prereg = bs_put(S, r1.K, T, s + SKEW_BASE[0]) - bs_put(S, r2.K, T, s + SKEW_BASE[1])
    sm = smile_fit(p, fwd)
    measured = None
    if sm:
        m1, m2 = math.log(r1.K / fwd), math.log(r2.K / fwd)
        measured = (bs_put(S, r1.K, T, sm["a"] + sm["b"] * m1 + sm["c"] * m1 ** 2)
                    - bs_put(S, r2.K, T, sm["a"] + sm["b"] * m2 + sm["c"] * m2 ** 2))

    # ---- decomposition: which assumption (short leg or wing) actually did the damage?
    pre_s, pre_w = s + SKEW_BASE[0], s + SKEW_BASE[1]
    real_s, real_w = float(r1.iv), float(r2.iv)
    c_pre = bs_put(S, r1.K, T, pre_s) - bs_put(S, r2.K, T, pre_w)
    c_rshort = bs_put(S, r1.K, T, real_s) - bs_put(S, r2.K, T, pre_w)
    c_rwing = bs_put(S, r1.K, T, pre_s) - bs_put(S, r2.K, T, real_w)
    c_rboth = bs_put(S, r1.K, T, real_s) - bs_put(S, r2.K, T, real_w)
    decomp = None
    if c_pre > 0:
        decomp = {
            "real_short_only_pct": round(100 * c_rshort / c_pre, 1),
            "real_wing_only_pct": round(100 * c_rwing / c_pre, 1),
            "real_both_pct": round(100 * c_rboth / c_pre, 1),
            "short_leg_damage_pct": round(100 * (c_rshort - c_pre) / c_pre, 1),
            "wing_damage_pct": round(100 * (c_rwing - c_pre) / c_pre, 1),
        }

    out = {
        "decomposition": decomp,
        "date": day, "S": round(S, 2), "forward": round(fwd, 2), "dte": dte,
        "vix": round(vix, 2), "skew_index": round(skew_idx, 2),
        "atm_iv_pct": round(atm_iv * 100, 2),
        "atm_minus_vix_vol_pts": round((atm_iv - s) * 100, 2),
        "K1": round(float(r1.K), 2), "K2": round(float(r2.K), 2),
        "iv_short_pct": round(float(r1.iv) * 100, 2),
        "iv_wing_pct": round(float(r2.iv) * 100, 2),
        "short_skew_vs_vix_vol_pts": round((float(r1.iv) - s) * 100, 2),
        "wing_skew_vs_vix_vol_pts": round((float(r2.iv) - s) * 100, 2),
        "delta_short": round(float(r1.bsdelta), 3) if np.isfinite(r1.bsdelta) else None,
        "delta_wing": round(float(r2.bsdelta), 3) if np.isfinite(r2.bsdelta) else None,
        "real_credit_usd": round(real_credit, 2),
        "flat_credit_usd": round(flat, 2),
        "prereg_credit_usd": round(prereg, 2),
        "measured_smile_credit_usd": round(measured, 2) if measured else None,
        "real_over_flat_pct": round(100 * (real_credit / flat - 1), 1) if flat > 0 else None,
        "real_over_prereg_pct": round(100 * (real_credit / prereg - 1), 1) if prereg > 0 else None,
        "real_credit_pct_width": round(100 * real_credit / width, 2),
        "wing_share_of_short_receipt_pct": round(100 * float(r2.ask) / float(r1.bid), 1),
        "smile": ({k: (round(v, 5) if isinstance(v, float) else v) for k, v in sm.items()}
                  if sm else None),
    }
    return out


# --------------------------------------------------------------------------------------------
# Part B: fit the measured skew to (VIX, SKEW)
# --------------------------------------------------------------------------------------------
def ols(X: np.ndarray, y: np.ndarray) -> dict:
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    pred = X @ coef
    resid = y - pred
    ss_res = float((resid ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return {"coef": [float(c) for c in coef],
            "r2": 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"),
            "resid_sd": float(resid.std(ddof=1)),
            "n": int(len(y))}


# --------------------------------------------------------------------------------------------
# Part C: re-price monthly across 2007-2026 with the fitted skew
# --------------------------------------------------------------------------------------------
def repriced_trades(spot: pd.Series, vix: pd.Series, skew: pd.Series,
                    fit_short: list[float], fit_wing: list[float],
                    gate: pd.Series | None = None) -> pd.DataFrame:
    """C5 structure, but sigma at each leg = VIX + fitted skew(VIX, SKEW)."""
    me = month_ends(spot[(spot.index >= "2007-01-01") & (spot.index <= OOS_END)])
    rows = []
    for i in range(len(me) - 1):
        t0, t1 = me[i], me[i + 1]
        if t0 not in vix.index or t1 not in spot.index or t0 not in skew.index:
            continue
        S0, S1 = float(spot[t0]), float(spot[t1])
        s = float(vix[t0]) / 100.0
        sk = float(skew[t0])
        T = max((t1 - t0).days, 1) / 365.0
        K1 = S0 * math.exp(-0.5 * s ** 2 * T - 0.75 * s * math.sqrt(T))
        K2 = S0 * math.exp(-0.5 * s ** 2 * T - 2.00 * s * math.sqrt(T))
        width = K1 - K2
        if width <= 0:
            continue
        x = np.array([1.0, s * 100.0, sk - 100.0])
        sig1 = s + float(np.dot(fit_short, x)) / 100.0
        sig2 = s + float(np.dot(fit_wing, x)) / 100.0
        if sig1 <= 0.01 or sig2 <= 0.01 or sig2 < sig1:
            continue
        credit = bs_put(S0, K1, T, sig1) - bs_put(S0, K2, T, sig2)
        if credit <= 0:
            continue
        traded = 1
        if gate is not None and float(gate.reindex([t0]).ffill().fillna(0.0).iloc[0]) <= 0:
            traded = 0
        comm = OPT_COMM_PER_CONTRACT * OPT_CONTRACTS_LEGS / 100.0
        pnl_gross = credit - max(K1 - S1, 0.0) + max(K2 - S1, 0.0)
        cost = OPT_SLIP_FRAC_OF_CREDIT * credit + comm
        rows.append({"entry": t0, "traded": traded,
                     "ret": ((pnl_gross - cost) / width) if traded else 0.0,
                     "credit_pct_width": credit / width * 100,
                     "sig_short_pct": sig1 * 100, "sig_wing_pct": sig2 * 100,
                     "width": width})
    d = pd.DataFrame(rows)
    if len(d):
        d.index = pd.DatetimeIndex(d["entry"])
    return d


def main() -> int:
    man = json.loads((CACHE / "manifest.json").read_text())
    days = sorted(man)
    vix_d = fetch("^VIX")
    skew_d = fetch("^SKEW")
    if vix_d is None or skew_d is None:
        print("FATAL: ^VIX or ^SKEW unavailable")
        return 2
    print(f"real chains: {len(days)} days {days[0]} -> {days[-1]}")
    print(f"^SKEW {len(skew_d)} rows {skew_d.index.min().date()} -> {skew_d.index.max().date()}")

    per_day = []
    for d in days:
        ts = pd.Timestamp(d)
        v = float(vix_d.asof(ts)) if len(vix_d[vix_d.index <= ts]) else float("nan")
        k = float(skew_d.asof(ts)) if len(skew_d[skew_d.index <= ts]) else float("nan")
        if not (np.isfinite(v) and np.isfinite(k)):
            continue
        m = day_metrics(d, v, k)
        if m:
            per_day.append(m)
    df = pd.DataFrame(per_day)
    print(f"days with a usable C5 spread: {len(df)}")

    summary = {
        "window": [df.date.min(), df.date.max()],
        "n_days": int(len(df)),
        "atm_minus_vix_vol_pts": {"mean": round(float((df.atm_iv_pct - df.vix).mean()), 2),
                                  "median": round(float((df.atm_iv_pct - df.vix).median()), 2),
                                  "sd": round(float((df.atm_iv_pct - df.vix).std()), 2)},
        "short_skew_vol_pts": {"mean": round(float(df.short_skew_vs_vix_vol_pts.mean()), 2),
                               "median": round(float(df.short_skew_vs_vix_vol_pts.median()), 2),
                               "sd": round(float(df.short_skew_vs_vix_vol_pts.std()), 2)},
        "wing_skew_vol_pts": {"mean": round(float(df.wing_skew_vs_vix_vol_pts.mean()), 2),
                              "median": round(float(df.wing_skew_vs_vix_vol_pts.median()), 2),
                              "sd": round(float(df.wing_skew_vs_vix_vol_pts.std()), 2),
                              "p10": round(float(df.wing_skew_vs_vix_vol_pts.quantile(.10)), 2),
                              "p90": round(float(df.wing_skew_vs_vix_vol_pts.quantile(.90)), 2)},
        "real_over_prereg_credit_pct": {
            "mean": round(float(df.real_over_prereg_pct.mean()), 1),
            "median": round(float(df.real_over_prereg_pct.median()), 1),
            "share_negative": round(float((df.real_over_prereg_pct < 0).mean()), 3)},
        "real_over_flat_credit_pct": {
            "mean": round(float(df.real_over_flat_pct.mean()), 1),
            "median": round(float(df.real_over_flat_pct.median()), 1)},
        "real_credit_pct_width_median": round(float(df.real_credit_pct_width.median()), 2),
        "wing_share_of_short_receipt_pct_median": round(
            float(df.wing_share_of_short_receipt_pct.median()), 1),
        "delta_short_median": (round(float(df.delta_short.dropna().median()), 3)
                               if df.delta_short.notna().any() else None),
        "delta_wing_median": (round(float(df.delta_wing.dropna().median()), 3)
                              if df.delta_wing.notna().any() else None),
    }
    print("\n" + json.dumps(summary, indent=1))

    # ---- Part B: skew surface
    X = np.column_stack([np.ones(len(df)), df.vix.to_numpy(dtype=float),
                         (df.skew_index - 100).to_numpy(dtype=float)])
    fit_short = ols(X, df.short_skew_vs_vix_vol_pts.to_numpy(dtype=float))
    fit_wing = ols(X, df.wing_skew_vs_vix_vol_pts.to_numpy(dtype=float))
    # a one-variable version, in case SKEW adds nothing
    X1 = np.column_stack([np.ones(len(df)), df.vix.to_numpy(dtype=float)])
    fit_wing_vixonly = ols(X1, df.wing_skew_vs_vix_vol_pts.to_numpy(dtype=float))
    print(f"\nwing skew fit  R2={fit_wing['r2']:.3f} resid_sd={fit_wing['resid_sd']:.2f} vol pts "
          f"coef={[round(c,4) for c in fit_wing['coef']]}")
    print(f"wing skew, VIX only  R2={fit_wing_vixonly['r2']:.3f} "
          f"resid_sd={fit_wing_vixonly['resid_sd']:.2f}")
    print(f"short skew fit R2={fit_short['r2']:.3f} resid_sd={fit_short['resid_sd']:.2f}")

    # ---- Part C: re-price 2007-2026
    spx = fetch("^GSPC")
    rv20 = np.log(spx).diff().rolling(20).std() * math.sqrt(252) * 100
    reg = pd.concat([vix_d.rename("vix"), rv20.rename("rv20")], axis=1).dropna()
    reg["vrp_past"] = reg.vix - reg.rv20
    reg["vrp_pct"] = reg.vrp_past.rolling(252, min_periods=120).rank(pct=True)
    g_c6 = ((reg.vrp_pct >= 0.5) & (reg.vix < 30)).astype(float)

    tr5 = repriced_trades(spx, vix_d, skew_d, fit_short["coef"], fit_wing["coef"], None)
    tr6 = repriced_trades(spx, vix_d, skew_d, fit_short["coef"], fit_wing["coef"], g_c6)
    spy_tr = fetch("SPY_TR", "adj")
    bench = perf(window(spy_tr.pct_change()), 252)

    def series(t):
        return pd.Series(t.ret.to_numpy(dtype=float), index=pd.DatetimeIndex(t.entry))

    s5, s6 = series(tr5), series(tr6)
    trial = [float(window(s).mean() / window(s).std(ddof=1)) for s in (s5, s6)
             if len(window(s)) > 12 and window(s).std() > 0]
    res = {}
    for nm, s in (("C5r_reprice_real_skew", s5), ("C6r_reprice_real_skew_gated", s6)):
        o, i = window(s), window_is(s)
        o2 = o.copy()
        o2.attrs = {"trials": len(trial), "trial_srs": trial}
        yr = {str(y): float((1 + g).prod() - 1) * 100 for y, g in o.groupby(o.index.year)}
        res[nm] = {"oos": perf(o, 12), "is": perf(i, 12), "nw_t": nw_t(o.to_numpy(), 3),
                   "dsr": dsr(o2), "oos_yearly_pct": yr,
                   "years_positive_share": float(np.mean([v > 0 for v in yr.values()])) if yr else float("nan")}

    # gate, identical clauses to the parent
    gate = {}
    for nm, d in res.items():
        po = d["oos"]
        if "sharpe" not in po:
            continue
        cl = {"net_return_positive": po["ann_return_pct"] > 0,
              "sharpe_beats_spy": po["sharpe"] > bench["sharpe"],
              "mdd_within_1p5x_spy": po["max_drawdown_pct"] >= 1.5 * bench["max_drawdown_pct"],
              "years_positive_ge_70pct": d["years_positive_share"] >= 0.70,
              "nw_t_ge_2": d["nw_t"] >= 2.0}
        gate[nm] = {"clauses": cl, "n_passed": int(sum(cl.values())),
                    "verdict": ("PASS" if all(cl.values())
                                else "CANDIDATE" if sum(cl.values()) >= 4 else "REFUTED")}

    # ---- how far is Part C extrapolating? the calibration only spans the VIX range seen
    vmin, vmax = float(df.vix.min()), float(df.vix.max())
    v_at = vix_d.reindex(tr5.index).ffill()
    outside = int(((v_at > vmax) | (v_at < vmin)).sum())
    extrap = {"calibration_vix_range": [round(vmin, 2), round(vmax, 2)],
              "calibration_wing_skew_range_vol_pts": [
                  round(float(df.wing_skew_vs_vix_vol_pts.min()), 2),
                  round(float(df.wing_skew_vs_vix_vol_pts.max()), 2)],
              "months_total": int(len(tr5)),
              "months_outside_range": outside,
              "share_outside": round(outside / max(len(tr5), 1), 3)}
    mask_in = (v_at <= vmax) & (v_at >= vmin)
    for nm, t in (("C5r", tr5), ("C6r", tr6)):
        sub = t[mask_in.reindex(t.index).fillna(False)]
        if len(sub) > 12:
            extrap[f"{nm}_inside_range_only_oos"] = perf(window(series(sub)), 12)

    # month-end real chains: the direct, no-extrapolation comparison
    me_days = set()
    me_all = month_ends(spx[(spx.index >= "2024-06-01") & (spx.index <= OOS_END)])
    for t in me_all:
        cand = [d for d in days if pd.Timestamp(d) <= t]
        if cand:
            me_days.add(cand[-1])
    month_end = df[df.date.isin(sorted(me_days))].to_dict("records")

    out = {"source": {"real_chains": "github.com/gar-c/OptionData (CBOE scrape)",
                      "skew": "^SKEW via yfinance", "vix": "^VIX via yfinance",
                      "note": "real chains exist only 2024-06 -> 2025-03; 2007-2026 in Part C "
                              "carries the measured skew back via ^SKEW, it is NOT real-chain data"},
           "real_chain_summary": summary, "skew_fit": {"short": fit_short, "wing": fit_wing,
                                                      "wing_vix_only": fit_wing_vixonly},
           "repriced": res, "gate": gate, "benchmark": bench, "extrapolation": extrap,
           "month_end_real": month_end, "per_day": per_day}
    OUT.write_text(json.dumps(out, indent=1, default=float))

    print(f"\n{'candidate':32s} {'ann%':>7s} {'vol%':>6s} {'SR':>6s} {'MDD%':>7s} "
          f"{'yrs+':>5s} {'t':>6s} {'DSR':>5s}  verdict")
    for nm, d in res.items():
        po = d["oos"]
        if "sharpe" not in po:
            continue
        print(f"{nm:32s} {po['ann_return_pct']:7.2f} {po['ann_vol_pct']:6.1f} "
              f"{po['sharpe']:6.2f} {po['max_drawdown_pct']:7.1f} "
              f"{d['years_positive_share']:5.2f} {d['nw_t']:6.2f} "
              f"{d['dsr'].get('dsr', float('nan')):5.2f}  {gate[nm]['verdict']}")
    print(f"SPY TR OOS: ann {bench['ann_return_pct']:.2f}% SR {bench['sharpe']:.2f} "
          f"MDD {bench['max_drawdown_pct']:.1f}%")
    print(f"\nextrapolation: calibration spans VIX {extrap['calibration_vix_range']}, "
          f"{outside}/{len(tr5)} months outside ({extrap['share_outside']:.1%})")
    for k in ("C5r_inside_range_only_oos", "C6r_inside_range_only_oos"):
        if k in extrap:
            v = extrap[k]
            print(f"  {k}: SR {v['sharpe']:+.2f} ann {v['ann_return_pct']:+.1f}% "
                  f"MDD {v['max_drawdown_pct']:.1f}% n={v['n']}")
    print(f"\nmonth-end real chains ({len(month_end)}):")
    for r in month_end:
        print(f"  {r['date']} VIX {r['vix']:5.2f} SKEW {r['skew_index']:6.2f} | "
              f"real {r['real_credit_usd']:6.2f} prereg {r['prereg_credit_usd']:6.2f} "
              f"({r['real_over_prereg_pct']:+6.1f}%) | wing {r['wing_skew_vs_vix_vol_pts']:+6.2f} vp")
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
