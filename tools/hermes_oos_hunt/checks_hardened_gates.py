#!/usr/bin/env python3
"""Hardened gate checks (post-swarm) for the OOS-hunt winners.

Adds the gates the swarm recommended:
  - tail-robustness: mean/PF must remain positive after dropping top-5% trades
  - minimum WR / skew guard for CRYPTO/MEMECOIN (WR>=35% or |skew|<2)
  - IS coverage: pre-2019 n >= 30 (or >= 1/3 of sample)
  - per-class net-edge: mean_net >= 1.5x cost_bps/100
Reports PASS/FAIL per strategy; writes results/gates_hardening.json.
"""
import json, os, statistics, math
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

def load(rid):
    rows = [json.loads(l) for l in open(os.path.join(HERE, f"evidence_{rid}.jsonl"), encoding="utf-8")]
    rows.sort(key=lambda r: r["entry_utc"])
    return rows

def check(rid, cls, cost):
    rows = load(rid)
    nets = [r["net_pct"] for r in rows]
    n = len(nets); mean = sum(nets)/n
    isr = [r for r in rows if r["entry_utc"] < "2019-01-01"]
    oos = [r for r in rows if r["entry_utc"] >= "2019-01-01"]
    k = max(1, round(n*0.05))
    trimmed = sorted(nets)[:n-k]
    t_mean = sum(trimmed)/len(trimmed)
    m3 = sum((x-mean)**3 for x in nets)/n
    m2 = sum((x-mean)**2 for x in nets)/n
    skew = m3/(m2**1.5) if m2 > 0 else 0
    wr = sum(1 for r in rows if r["gross_pct"] > 0)/n*100
    res = {
        "strategy": rid, "class": cls, "n": n, "mean": mean,
        "is_n": len(isr), "oos_n": len(oos),
        "mean_after_drop_top5": t_mean,
        "top5_drop_keeps_positive": t_mean > 0,
        "skew": round(skew,2), "wr": round(wr,1),
        "wr_or_skew_guard": (wr >= 35 or abs(skew) < 2),
        "is_coverage_pass": len(isr) >= 30 or len(isr) >= max(1, n//3),
        "net_edge_1_5x_cost": mean >= 1.5*cost/100.0,
    }
    res["hardened_all_pass"] = (res["top5_drop_keeps_positive"] and
                                res["wr_or_skew_guard"] and
                                res["is_coverage_pass"] and
                                res["net_edge_1_5x_cost"])
    return res

if __name__ == "__main__":
    SPECS = [("R2_best_six_months", "EQUITY", 30),
             ("R18_crypto_monthly_rp_mom", "CRYPTO", 40),
             ("R13_meme_rev", "MEMECOIN", 40)]
    out = [check(*s) for s in SPECS]
    json.dump(out, open(os.path.join(HERE, "results", "gates_hardening.json"), "w", encoding="utf-8"), indent=2)
    for r in out:
        print(f"{r['strategy']:34s} hardened_all_pass={r['hardened_all_pass']} "
              f"(tail {r['mean_after_drop_top5']:+.2f}%, IS n={r['is_n']}, "
              f"WR {r['wr']:.0f}%, skew {r['skew']})")
