#!/usr/bin/env python3
"""Incremental-value test for H-FORCED-FLOW (see the sealed prereg).

Answers the only question that matters: do cascade events carry information BEYOND the
trailing return already visible in OHLCV?

Three checks, all on non-overlapping rows:
  1. OLS  fwd_h ~ a + b*r_1h + c*event   -> c is the mechanism's alpha over price history
  2. decile-matched difference: event rows vs rows in the same trailing-return decile
  3. permutation p-value for the raw event-vs-all difference (labels shuffled within symbol)
"""
import json, sys
import numpy as np
import pandas as pd
sys.path.insert(0, "tools/research")
from forced_flow_orderflow import build_panel, annotate, nonoverlap, H_COLS, COST_BP

SYMS = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
EVENTS = ["sell_cascade", "buy_cascade"]
NPERM = 200


def ols_hc0(y, X):
    X = np.column_stack([np.ones(len(y)), X])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    XtXi = np.linalg.pinv(X.T @ X)
    S = (X * resid[:, None])
    cov = XtXi @ (S.T @ S) @ XtXi
    se = np.sqrt(np.diag(cov))
    return beta, se


def perm_p(df, col, hb, h, observed, nperm=NPERM, seed=7):
    """Shuffle the event labels within the symbol, keep the same number of events,
    re-run the non-overlap selection, and compare the resulting event mean to observed."""
    rng = np.random.default_rng(seed)
    vals = np.empty(nperm)
    flags = df[col].to_numpy().copy()
    for i in range(nperm):
        rng.shuffle(flags)
        tmp = df.copy()
        tmp[col] = flags
        sel = nonoverlap(tmp, col, hb)
        vals[i] = sel[f"fwd_{h}"].mean() * 1e4
    p = float((np.abs(vals) >= abs(observed)).mean())
    return p, float(np.nanmean(vals)), float(np.nanstd(vals))


def analyse(sym):
    panel = build_panel(sym)
    if panel is None:
        return None
    df = annotate(panel)
    split = int(len(df) * 0.60)
    df = df.assign(period=np.where(np.arange(len(df)) < split, "IS", "OOS"))
    out = {"symbol": sym, "cells": {}}
    for h, hb in H_COLS.items():
        for period in ["IS", "OOS"]:
            sub = df[df["period"] == period].copy()
            if len(sub) < 200:
                continue
            rec = {}
            for ev in EVENTS:
                e = nonoverlap(sub, ev, hb)
                base = sub
                if len(e) < 5:
                    rec[ev] = {"n": int(len(e)), "note": "n<5"}
                    continue
                diff_bp = float((e[f"fwd_{h}"].mean() - base[f"fwd_{h}"].mean()) * 1e4)
                # regression on the event rows plus all rows, controlling for r_1h
                both = pd.concat([base.assign(_ev=0.0), e.assign(_ev=1.0)])
                both = both.dropna(subset=[f"fwd_{h}", "r_1h"])
                beta, se = ols_hc0(both[f"fwd_{h}"].to_numpy(),
                                   both[["r_1h", "_ev"]].to_numpy())
                # decile-matched control
                both["_dec"] = pd.qcut(both["r_1h"], 10, labels=False, duplicates="drop")
                ev_rows = both[both["_ev"] == 1]
                ctrl = both[(both["_ev"] == 0) &
                            both["_dec"].isin(ev_rows["_dec"].unique())]
                matched_bp = float((ev_rows[f"fwd_{h}"].mean() -
                                    ctrl[f"fwd_{h}"].mean()) * 1e4) if len(ctrl) else np.nan
                obs = float(e[f"fwd_{h}"].mean() * 1e4)
                p, null_mu, null_sd = perm_p(sub, ev, hb, h, obs)
                rec[ev] = {"n": int(len(e)),
                           "event_bp": obs,
                           "vs_all_bp": diff_bp,
                           "net_bp": obs - COST_BP,
                           "coef_ev_bp": float(beta[2] * 1e4),
                           "se_ev_bp": float(se[2] * 1e4),
                           "t_ev": float(beta[2] / se[2]) if se[2] > 0 else np.nan,
                           "coef_r1h": float(beta[1]),
                           "t_r1h": float(beta[1] / se[1]) if se[1] > 0 else np.nan,
                           "matched_bp": matched_bp,
                           "perm_p": p, "null_mu_bp": null_mu, "null_sd_bp": null_sd}
            out["cells"][f"{h}|{period}"] = rec
    return out


def main():
    res = [r for r in (analyse(s) for s in SYMS) if r]
    payload = {"prereg": "research/prereg_forced_flow_orderflow_2026-11-30.md",
               "bonferroni_alpha": 0.05 / 6, "per_symbol": res}
    # pooled view: equal weight per symbol, plus Stouffer z across symbols
    pooled = {}
    for key in res[0]["cells"]:
        pooled[key] = {}
        for ev in EVENTS:
            rows = [r["cells"][key].get(ev) for r in res]
            rows = [x for x in rows if x and "t_ev" in x and x["t_ev"] == x["t_ev"]]
            if not rows:
                continue
            ts = np.array([x["t_ev"] for x in rows])
            pooled[key][ev] = {
                "symbols": len(rows),
                "mean_event_bp": float(np.mean([x["event_bp"] for x in rows])),
                "mean_vs_all_bp": float(np.mean([x["vs_all_bp"] for x in rows])),
                "mean_matched_bp": float(np.nanmean([x["matched_bp"] for x in rows])),
                "mean_coef_ev_bp": float(np.mean([x["coef_ev_bp"] for x in rows])),
                "stouffer_z": float(ts.sum() / np.sqrt(len(ts))),
                "n_total": int(np.sum([x["n"] for x in rows])),
                "sign_consistent": int(np.sum([x["coef_ev_bp"] > 0 for x in rows])),
                "median_perm_p": float(np.median([x["perm_p"] for x in rows])),
            }
    payload["pooled"] = pooled
    with open("research/FORCED_FLOW_INCREMENTAL_2026-11-30.json", "w") as f:
        json.dump(payload, f, indent=1)
    for key, evs in pooled.items():
        for ev, v in evs.items():
            print(f"{key:8s} {ev:13s} n={v['n_total']:5d} ev={v['mean_event_bp']:8.1f}bp "
                  f"vs_all={v['mean_vs_all_bp']:+7.1f} matched={v['mean_matched_bp']:+7.1f} "
                  f"coef={v['mean_coef_ev_bp']:+7.1f} Z={v['stouffer_z']:+5.2f} "
                  f"sign+={v['sign_consistent']}/{v['symbols']} p_med={v['median_perm_p']:.3f}")
    print("wrote research/FORCED_FLOW_INCREMENTAL_2026-11-30.json")


if __name__ == "__main__":
    main()
