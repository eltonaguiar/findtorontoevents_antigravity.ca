#!/usr/bin/env python3
"""H-290: does H-285's crash gate pay for its lost return in drawdown terms?

H-285 was rejected on mean return per trade (OOS 0.838% vs base 1.031%). That is
the wrong scorecard for a crash gate: a tail-risk instrument is *expected* to give
up mean return and buy back drawdown. This builds the daily portfolio equity
curve for both books and compares CAGR, max drawdown and Calmar.

Mechanics are imported from the H-285 lab so the trades are identical to the ones
already reported; the only new thing here is the risk measurement.

Curve assumptions (stated because they move the answer):
  * the top-3 book is fully invested at 1/3 per name, rebalanced monthly;
  * weights are applied with a one-day lag to close-to-close returns, so the
    entry-day overnight gap is not counted as owned return;
  * 8 bps round trip is charged on each entry (turnover * 8bps);
  * cash earns 0% when the gate is closed or no book is held - conservative and
    identical across both arms.

Pre-registered as H-290 (commit 31fd486) BEFORE this file was run.

    python3 tools/h290_et02_crashgate_calmar.py [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.h284_variation_lab import SECTORS, et02, frame  # noqa: E402

IS_END = "2018-12-31"
OOS_START = "2019-01-01"
COST_BPS = 8.0


def equity_curve(trades, cal):
    """Daily NAV from a trade list, 1/3 per name, lagged weights, entry costs."""
    close = pd.DataFrame({s: frame(s)["close"] for s in SECTORS}).reindex(cal).ffill()
    rets = close.pct_change().fillna(0.0)
    W = pd.DataFrame(0.0, index=cal, columns=SECTORS)
    for t in trades:
        s = t["symbol"]
        if s not in W.columns:
            continue
        held = (cal >= t["entry_ts"]) & (cal < t["exit_ts"])
        W.loc[held, s] += 1.0 / 3.0
    gross = (W.shift(1).fillna(0.0) * rets).sum(axis=1)
    turnover = W.diff().abs().sum(axis=1).fillna(W.abs().sum(axis=1))
    net = gross - turnover * (COST_BPS / 10000.0)
    return (1.0 + net).cumprod(), W, net


def window_stats(nav, net, start=None, end=None):
    n = nav.copy()
    r = net.copy()
    if start:
        n, r = n[n.index >= start], r[r.index >= start]
    if end:
        n, r = n[n.index <= end], r[r.index <= end]
    if len(n) < 30:
        return {"days": len(n)}
    cagr = (n.iloc[-1] / n.iloc[0]) ** (252.0 / len(n)) - 1.0
    dd = (n / n.cummax() - 1.0).min()
    calmar = (cagr / abs(dd)) if dd < 0 else float("inf")
    vol = r.std() * np.sqrt(252)
    return {"days": len(n), "cagr_pct": round(cagr * 100, 2),
            "max_dd_pct": round(dd * 100, 2), "calmar": round(calmar, 2),
            "ann_vol_pct": round(float(vol) * 100, 2),
            "sharpe": round(float(r.mean() / r.std() * np.sqrt(252)), 2) if r.std() else None,
            "total_x": round(float(n.iloc[-1] / n.iloc[0]), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()

    cal = frame("SPY").index
    base_tr = et02(gated=False)
    gate_tr = et02(gated=True)
    if not base_tr or not gate_tr:
        print("no trades - panel missing")
        return 1

    nav_b, W_b, net_b = equity_curve(base_tr, cal)
    nav_g, W_g, net_g = equity_curve(gate_tr, cal)

    out = {}
    for label, nav, net, W in (("base", nav_b, net_b, W_b), ("gated", nav_g, net_g, W_g)):
        out[label] = {
            "full": window_stats(nav, net),
            "is": window_stats(nav, net, end=IS_END),
            "oos": window_stats(nav, net, start=OOS_START),
            "exposure_pct": round(float((W.sum(axis=1) > 0).mean()) * 100, 1),
            "trades": None,
        }
    out["base"]["trades"] = len(base_tr)
    out["gated"]["trades"] = len(gate_tr)

    print("Daily equity curve, ET-02 base vs H-285 crash gate\n")
    hdr = "%-8s %-6s %8s %8s %7s %7s %8s %7s" % (
        "book", "window", "CAGR%", "maxDD%", "Calmar", "Sharpe", "annVol%", "total x")
    print(hdr)
    print("-" * len(hdr))
    for label in ("base", "gated"):
        for w in ("full", "is", "oos"):
            s = out[label][w]
            print("%-8s %-6s %8s %8s %7s %7s %8s %7s" % (
                label, w, s.get("cagr_pct"), s.get("max_dd_pct"), s.get("calmar"),
                s.get("sharpe"), s.get("ann_vol_pct"), s.get("total_x")))
    print("\ntrades: base %d, gated %d | time invested: base %.1f%%, gated %.1f%%"
          % (len(base_tr), len(gate_tr), out["base"]["exposure_pct"], out["gated"]["exposure_pct"]))

    # ---- pre-registered decision rule
    ob, og = out["base"]["oos"], out["gated"]["oos"]
    fb, fg = out["base"]["full"], out["gated"]["full"]
    calmar_ratio_oos = (og["calmar"] / ob["calmar"]) if ob["calmar"] else None
    cagr_ratio_oos = (og["cagr_pct"] / ob["cagr_pct"]) if ob["cagr_pct"] else None
    calmar_ratio_full = (fg["calmar"] / fb["calmar"]) if fb["calmar"] else None

    checks = {
        "oos_calmar_up_25pct": calmar_ratio_oos is not None and calmar_ratio_oos >= 1.25,
        "oos_keeps_75pct_cagr": cagr_ratio_oos is not None and cagr_ratio_oos >= 0.75,
        "full_sample_agrees": calmar_ratio_full is not None and calmar_ratio_full >= 1.0,
    }
    verdict = "JUSTIFIED" if all(checks.values()) else "NOT JUSTIFIED"

    print("\nOOS: Calmar %.2f -> %.2f (x%.2f) | CAGR %.2f%% -> %.2f%% (retains %.0f%%)"
          % (ob["calmar"], og["calmar"], calmar_ratio_oos or float("nan"),
             ob["cagr_pct"], og["cagr_pct"], (cagr_ratio_oos or 0) * 100))
    print("FULL: Calmar %.2f -> %.2f (x%.2f) | maxDD %.1f%% -> %.1f%%"
          % (fb["calmar"], fg["calmar"], calmar_ratio_full or float("nan"),
             fb["max_dd_pct"], fg["max_dd_pct"]))
    print("\nH-290 VERDICT: %s" % verdict)
    for k, v in checks.items():
        print("   %-24s %s" % (k, "ok" if v else "MISS"))

    if a.json:
        out["verdict"] = {"result": verdict, "checks": checks,
                          "oos_calmar_ratio": round(calmar_ratio_oos, 3) if calmar_ratio_oos else None,
                          "oos_cagr_retention": round(cagr_ratio_oos, 3) if cagr_ratio_oos else None,
                          "full_calmar_ratio": round(calmar_ratio_full, 3) if calmar_ratio_full else None}
        with open(a.json, "w") as fh:
            json.dump(out, fh, indent=1, default=str)
        print("wrote", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
