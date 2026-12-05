#!/usr/bin/env python3
"""stats.py — the hub's own statistics, reimplemented stdlib-only.

Definitions are copied from tools/hub_pick_audit.py (stats(), halves()) so a
challenger is scored with the SAME ruler the leaderboard uses:

  * clustered t: cluster on ENTRY DATE only (six FX pairs opened the same day
    are one bet), take the mean of the cluster means, divide by sd/sqrt(k);
  * split-half: cut on the median entry date, re-measure each half, require
    the same sign of the mean;
  * PF and win rate on net returns.

Added here (not in the hub audit): a seeded calendar-month block bootstrap of
the mean, so an outlier month can be seen moving the whole result.
"""
from __future__ import annotations

import math
import random


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def _sd(xs):
    n = len(xs)
    if n < 2:
        return None
    mu = sum(xs) / n
    var = sum((x - mu) ** 2 for x in xs) / (n - 1)
    return var ** 0.5


def _tstat(xs):
    if len(xs) < 2:
        return None
    mu = sum(xs) / len(xs)
    sd = _sd(xs)
    return mu / (sd / len(xs) ** 0.5) if sd else None


def trade_stats(trades):
    """Score a list of trade dicts (net_pct, entry_date).

    Mirrors hub_pick_audit.stats(): per-row n/mean/t/t_clustered/pf/win_rate.
    """
    nets = [t["net_pct"] for t in trades if t.get("net_pct") is not None]
    n = len(nets)
    if not n:
        return {"n": 0}
    by_day = {}
    for t in trades:
        if t.get("net_pct") is None:
            continue
        by_day.setdefault(str(t["entry_date"])[:10], []).append(t["net_pct"])
    day_means = [sum(v) / len(v) for v in by_day.values()]
    wins = [x for x in nets if x > 0]
    gross = sum(wins)
    loss = -sum(x for x in nets if x <= 0)
    out = {
        "n": n,
        "mean_net_pct": round(sum(nets) / n, 4),
        "t": _round(_tstat(nets)),
        "t_clustered": _round(_tstat(day_means)),
        "n_clusters": len(day_means),
        "pf": _round(gross / loss) if loss > 0 else None,
        "win_rate": round(100.0 * len(wins) / n, 1),
    }
    return out


def split_half(trades):
    """Cut on median entry date and re-measure each half (hub halves())."""
    pts = sorted((str(t["entry_date"])[:10], t["net_pct"]) for t in trades
                 if t.get("net_pct") is not None and t.get("entry_date"))
    if len(pts) < 20:
        return None
    mid = pts[len(pts) // 2][0]
    first = [{"net_pct": x, "entry_date": d} for d, x in pts if d < mid]
    second = [{"net_pct": x, "entry_date": d} for d, x in pts if d >= mid]
    if len(first) < 10 or len(second) < 10:
        return None
    a, b = trade_stats(first), trade_stats(second)
    same = (a["mean_net_pct"] > 0) == (b["mean_net_pct"] > 0)
    return {
        "cut": mid,
        "first": {"n": a["n"], "mean": a["mean_net_pct"], "t_cl": a["t_clustered"]},
        "second": {"n": b["n"], "mean": b["mean_net_pct"], "t_cl": b["t_clustered"]},
        "sign_stable": same,
        "both_positive": a["mean_net_pct"] > 0 and b["mean_net_pct"] > 0,
    }


def block_bootstrap(trades, reps=2000, seed=20261204):
    """Calendar-month block bootstrap CI of the mean net return.

    Each month's trades are a block (they move together); resample months with
    replacement, average the trade means of the drawn months. Guards against a
    result that is one lucky month (e.g. the volmageddon tail in a short-VXX
    rule).
    """
    nets = [t["net_pct"] for t in trades if t.get("net_pct") is not None]
    if len(nets) < 10:
        return None
    months = {}
    for t in trades:
        if t.get("net_pct") is None:
            continue
        m = str(t["entry_date"])[:7]
        months.setdefault(m, []).append(t["net_pct"])
    blocks = list(months.values())
    k = len(blocks)
    if k < 4:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(reps):
        pooled = []
        for _ in range(k):
            pooled.extend(blocks[rng.randrange(k)])
        means.append(sum(pooled) / len(pooled))
    means.sort()
    lo = means[int(0.025 * reps)]
    hi = means[int(0.975 * reps) - 1]
    return {"lo": round(lo, 4), "hi": round(hi, 4), "months": k, "reps": reps}


def top_symbol_share(trades):
    """Largest share of total net PnL held by one symbol-month (audit gate).

    The hub's ELIMINATED rule includes "one symbol/month > 60% of net PnL";
    compute the symbol-month share so a challenger cannot hide behind a single
    cluster.
    """
    nets = [t["net_pct"] for t in trades if t.get("net_pct") is not None]
    if not nets:
        return None
    total_pos = sum(x for x in nets if x > 0)
    if total_pos <= 0:
        return 0.0
    share = {}
    for t in trades:
        if t.get("net_pct") is None or t["net_pct"] <= 0:
            continue
        key = "%s|%s" % (t.get("symbol", "?"), str(t["entry_date"])[:7])
        share[key] = share.get(key, 0.0) + t["net_pct"]
    if not share:
        return 0.0
    return round(100.0 * max(share.values()) / total_pos, 1)


def _round(x, nd=3):
    return round(x, nd) if isinstance(x, float) else x


def survival_gate(row, cost_2x_row):
    """Apply the six-part gate from the plan to one challenger result dict."""
    st = row["stats"]
    sh = row.get("split_half")
    bs = row.get("bootstrap")
    checks = {
        "duplicates_removed": row.get("dups_removed", 0) == 0,
        "clustered_t_ge_2": (st.get("t_clustered") or 0) >= 2.0,
        "split_half_stable": bool(sh and sh["sign_stable"] and sh["both_positive"]),
        "bootstrap_ci_gt_0": bool(bs and bs["lo"] > 0),
        "beats_class_baseline": (row.get("excess_vs_baseline") or 0) > 0,
        "survives_2x_cost": (cost_2x_row["stats"].get("mean_net_pct") or 0) > 0,
    }
    return checks, all(checks.values())
