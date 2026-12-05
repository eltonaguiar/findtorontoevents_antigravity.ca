#!/usr/bin/env python3
"""H-289: ET-02's 12-1 momentum on a held-out ETF universe (pre-registered).

ET-02 was selected on SPY/QQQ/GLD/TLT/IWM. This script applies the IDENTICAL
mechanics - 231-bar return lagged 21 bars, month-end top-3 of 5 equal weight,
21-bar hold, next-open fills, 8 bps round trip - to assets the search never saw:
HYG, LQD, IEF, SHY, VXX.

Two controls make the result interpretable:
  * the original universe is run through the same code path, so if its numbers
    do not match the registry's ET-02 figures the harness is wrong and nothing
    else here can be believed;
  * the declared secondary (HYG/LQD/IEF/SHY, top-2, no VXX) is reported because
    VXX is a volatility ETN whose structural decay can dominate its momentum.

Registered in reports/hypothesis_registry.json as H-289 and committed to main at
93fed2d BEFORE any held-out price series was read.

    python3 tools/h289_et02_holdout.py [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.registry_measure import COST, frame, mk, stats  # noqa: E402

IS_END = "2018-12-31"
OOS_START = "2019-01-01"

SELECTION = ["SPY", "QQQ", "GLD", "TLT", "IWM"]      # ET-02 was chosen here
HOLDOUT = ["HYG", "LQD", "IEF", "SHY", "VXX"]        # never used in selection
SECONDARY = ["HYG", "LQD", "IEF", "SHY"]             # declared up front


def book(syms, top_k):
    """ET-02 mechanics verbatim, parameterised only by universe and top_k."""
    cal = frame("SPY")
    frames = {s: frame(s) for s in syms}
    if cal is None or any(v is None for v in frames.values()):
        return []
    r = pd.concat([frames[s]["close"].pct_change(231).shift(21) for s in syms], axis=1).dropna()
    r.columns = syms
    out = []
    for i in range(0, len(cal) - 23, 21):
        pos = r.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = r.iloc[pos].nlargest(top_k).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - 22:
                continue
            out.append(mk(s, "LONG", p, df["open"].iloc[p], p + 21,
                          df["open"].iloc[p + 21], "REBALANCE", df, COST["ETF"]))
    return out


def split(tr):
    return ([t for t in tr if t["entry_ts"] <= IS_END],
            [t for t in tr if t["entry_ts"] >= OOS_START])


def boot(vals, n=800, seed=7):
    if len(vals) < 5:
        return (None, None)
    rnd = random.Random(seed)
    m = sorted(sum(rnd.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return (round(m[int(0.025 * n)], 3), round(m[int(0.975 * n) - 1], 3))


def report(name, trades, expect=None):
    is_, oos = split(trades)
    a, b = stats(is_), stats(oos)
    ci = boot([t["net_pct"] for t in trades])
    by_sym = {}
    for t in trades:
        by_sym.setdefault(t["symbol"], []).append(t["net_pct"])
    syms = {k: (round(sum(v) / len(v), 3), len(v)) for k, v in by_sym.items()}
    print("\n=== %s ===" % name)
    print("  IS : n=%-4d mean=%8s t=%6s pf=%s" % (a["n"], a.get("mean_net_pct"), a.get("t"), a.get("pf")))
    print("  OOS: n=%-4d mean=%8s t=%6s pf=%s" % (b["n"], b.get("mean_net_pct"), b.get("t"), b.get("pf")))
    print("  all: n=%-4d mean=%8s t=%6s pf=%s wr=%s" % (
        stats(trades)["n"], stats(trades).get("mean_net_pct"), stats(trades).get("t"),
        stats(trades).get("pf"), stats(trades).get("wr")))
    print("  95%% bootstrap CI of the mean: %s" % (ci,))
    print("  per symbol (mean, n): %s" % syms)
    if expect:
        print("  control: registry ET-02 says IS mean=%s t=%s | OOS mean=%s t=%s"
              % (expect[0], expect[1], expect[2], expect[3]))
    return {"is": a, "oos": b, "all": stats(trades), "ci95": ci,
            "by_symbol": syms, "trades": trades, "n": len(trades)}


def verdict(res):
    """Pre-registered gate from H-289. No post-hoc clause is added here."""
    a, b = res["is"], res["oos"]
    checks = {
        "n_is_ge_30": a["n"] >= 30,
        "n_oos_ge_30": b["n"] >= 30,
        "mean_is_gt_0": (a.get("mean_net_pct") or -1) > 0,
        "mean_oos_gt_0": (b.get("mean_net_pct") or -1) > 0,
        "oos_t_ge_2": (b.get("t") or -1) >= 2.0,
        "ci_low_gt_0": (res["ci95"][0] is not None and res["ci95"][0] > 0),
        "same_sign": ((a.get("mean_net_pct") or 0) * (b.get("mean_net_pct") or 0)) > 0,
    }
    return ("PASS" if all(checks.values()) else "FAIL"), checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    payload = {}

    payload["control_selection"] = report("CONTROL - ET-02's own universe (SPY/QQQ/GLD/TLT/IWM, top-3)",
                                          book(SELECTION, 3),
                                          expect=(0.614, 2.64, 1.031, 3.33))
    payload["holdout"] = report("PRIMARY - held-out (HYG/LQD/IEF/SHY/VXX, top-3)", book(HOLDOUT, 3))
    payload["secondary"] = report("SECONDARY (declared) - HYG/LQD/IEF/SHY, top-2", book(SECONDARY, 2))

    v, checks = verdict(payload["holdout"])
    payload["verdict"] = {"result": v, "checks": checks}
    print("\nH-289 PRIMARY VERDICT: %s" % v)
    for k, ok in checks.items():
        print("   %-16s %s" % (k, "ok" if ok else "MISS"))

    if a.json:
        with open(a.json, "w") as fh:
            json.dump(payload, fh, indent=1, default=str)
        print("wrote", a.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
