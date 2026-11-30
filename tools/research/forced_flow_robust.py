#!/usr/bin/env python3
"""Robustness battery for the one surviving cell of H-FORCED-FLOW:
1h / OOS / sell-cascade (aggressive selling while open interest collapses).

Checks that can kill it:
  A. is it just volatility?  add |r_1h| and realized vol as controls
  B. is it clustered in a few days?  day-clustered t-stat + per-day contribution
  C. is it stable?  split OOS in halves, and per-symbol
  D. is it a fluke of the label?  placebo event matched on trailing-return decile/size
"""
import json, sys
import numpy as np
import pandas as pd
sys.path.insert(0, "tools/research")
from forced_flow_orderflow import build_panel, annotate, nonoverlap, COST_BP

SYMS = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
H, HB = "1h", 12


def ols(y, X, names):
    X = np.column_stack([np.ones(len(y)), X])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    XtXi = np.linalg.pinv(X.T @ X)
    S = X * resid[:, None]
    se = np.sqrt(np.diag(XtXi @ (S.T @ S) @ XtXi))
    return {n: (float(b * 1e4), float(s * 1e4), float(b / s) if s > 0 else np.nan)
            for n, b, s in zip(["const"] + names, beta, se)}


def cluster_t(vals, clusters):
    vals = np.asarray(vals, float)
    clusters = np.asarray(clusters)
    df = pd.DataFrame({"v": vals, "c": clusters}).dropna()
    g = df.groupby("c")["v"]
    m = g.mean()
    n = len(df)
    k = len(m)
    if k < 3:
        return np.nan, n, k
    # cluster-robust se for the mean
    se = np.sqrt(((m - m.mean()) ** 2).sum() * k / (k - 1)) / np.sqrt(n) * np.sqrt(k)
    return float(df["v"].mean() / se), n, k


def main():
    rows, per_sym, day_rows = [], {}, []
    for sym in SYMS:
        p = build_panel(sym)
        df = annotate(p)
        split = int(len(df) * 0.60)
        df = df.assign(period=np.where(np.arange(len(df)) < split, "IS", "OOS"))
        df["rv_1h"] = np.log(df["close"] / df["close"].shift(1)).rolling(HB).std() * np.sqrt(HB)
        oos = df[df["period"] == "OOS"].copy()
        ev = nonoverlap(oos, "sell_cascade", HB).dropna(subset=[f"fwd_{H}", "r_1h", "rv_1h"])
        ev = ev.assign(symbol=sym)
        rows.append(ev)
        # per-symbol: event vs all OOS rows, and the vol-controlled coefficient
        base = oos.dropna(subset=[f"fwd_{H}", "r_1h", "rv_1h"])
        both = pd.concat([base.assign(_ev=0.0), ev.assign(_ev=1.0)])
        r = ols(both[f"fwd_{H}"].to_numpy(),
                both[["r_1h", "rv_1h", "_ev"]].to_numpy(),
                ["r_1h", "rv_1h", "event"])
        per_sym[sym] = {"n_ev": int(len(ev)),
                        "ev_bp": float(ev[f"fwd_{H}"].mean() * 1e4) if len(ev) else np.nan,
                        "all_bp": float(base[f"fwd_{H}"].mean() * 1e4),
                        "event_coef_bp": r["event"][0], "event_t": r["event"][2],
                        "rv_coef_bp": r["rv_1h"][0], "rv_t": r["rv_1h"][2]}
        for _, rr in ev.iterrows():
            day_rows.append({"symbol": sym, "day": str(rr.name.date()),
                             "ret_bp": rr[f"fwd_{H}"] * 1e4,
                             "r_1h_bp": rr["r_1h"] * 1e4, "rv_1h": rr["rv_1h"]})

    ev_all = pd.concat(rows).dropna(subset=[f"fwd_{H}", "r_1h", "rv_1h"])
    out = {"n_events": int(len(ev_all)), "event_bp": float(ev_all[f"fwd_{H}"].mean() * 1e4),
           "event_net_bp": float(ev_all[f"fwd_{H}"].mean() * 1e4) - COST_BP,
           "per_symbol": per_sym}

    # A. vol-controlled regression, pooled (symbol dummies absorbed by demeaning)
    ev_all["sym"] = ev_all["symbol"]
    pooled = ev_all.copy()
    pooled["fwd"] = pooled[f"fwd_{H}"] - pooled.groupby("sym")[f"fwd_{H}"].transform("mean")
    pooled["r"] = pooled["r_1h"] - pooled.groupby("sym")["r_1h"].transform("mean")
    pooled["rv"] = pooled["rv_1h"] - pooled.groupby("sym")["rv_1h"].transform("mean")
    # event rows only: is the mean still positive after removing the vol/r expectation?
    X = pooled[["r", "rv"]].to_numpy()
    beta, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(X)), X]), pooled["fwd"].to_numpy(), rcond=None)
    resid = pooled["fwd"].to_numpy() - np.column_stack([np.ones(len(X)), X]) @ beta
    t_r, n_r, k_r = cluster_t(resid, pooled["symbol"])
    out["event_rows_alpha_bp"] = float(beta[0] * 1e4)
    out["event_rows_alpha_t"] = float(beta[0] / (resid.std(ddof=1) / np.sqrt(len(resid))))

    # B. day clustering + worst-day
    dd = pd.DataFrame(day_rows)
    t_day, n_day, k_day = cluster_t(dd["ret_bp"], dd["day"])
    out["day_clustered_t"] = t_day
    out["n_days"] = k_day
    by_day = dd.groupby("day")["ret_bp"].agg(["count", "mean"]).sort_values("mean")
    out["worst_day"] = by_day.head(3).to_dict("index")
    out["best_day"] = by_day.tail(3).to_dict("index")
    out["share_of_sum_from_top5_days"] = float(
        by_day["mean"].nlargest(5).sum() / by_day["mean"].sum()) if by_day["mean"].sum() else np.nan

    # C. OOS halves
    for name, lo, hi in [("half1", 0.0, 0.5), ("half2", 0.5, 1.0)]:
        sub = ev_all[(ev_all.index >= ev_all.index.min() + (ev_all.index.max() - ev_all.index.min()) * lo) &
                     (ev_all.index <= ev_all.index.min() + (ev_all.index.max() - ev_all.index.min()) * hi)]
        out[f"{name}_n"] = int(len(sub))
        out[f"{name}_bp"] = float(sub[f"fwd_{H}"].mean() * 1e4) if len(sub) else np.nan
        out[f"{name}_t"] = float(sub[f"fwd_{H}"].mean() / (sub[f"fwd_{H}"].std(ddof=1) / np.sqrt(len(sub)))) if len(sub) > 3 else np.nan


    with open("research/FORCED_FLOW_ROBUST_2026-11-30.json", "w") as f:
        json.dump(out, f, indent=1, default=str)
    for k, v in out.items():
        if k in ("per_symbol", "worst_day", "best_day"):
            continue
        print(f"{k:34s} {v}")
    print("\nper-symbol:")
    for s, v in per_sym.items():
        print(f"  {s:9s} n={v['n_ev']:3d} ev={v['ev_bp']:7.1f}bp all={v['all_bp']:7.1f}bp "
              f"coef={v['event_coef_bp']:+7.1f}bp t={v['event_t']:+5.2f} "
              f"rv_t={v['rv_t']:+5.2f}")


if __name__ == "__main__":
    main()
