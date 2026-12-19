#!/usr/bin/env python3
"""Monitor for the pre-registered H-119 trailing-20 filter.

Spec: docs/PREREG_h119_trailing20_filter_20261219.md
Only rows closed AFTER FORWARD_START count toward the gate; earlier rows are used
solely as the trailing window's history (they are in-sample and are never counted).

Run: python tools/h119_trailing20_monitor.py [--ledger reports/forward_observations.jsonl]
"""
import argparse
import json
import statistics

HYPOTHESIS = "H-119"
WINDOW = 20
FORWARD_START = "2026-12-19T18:20:00Z"
GATE = {"min_n": 100, "min_t": 1.96, "min_pf": 1.2, "max_dd_pct": -35.0}


def net_ret(row):
    """Net return of one ledger row, or None if it cannot be priced."""
    try:
        entry, exit_ = float(row["entry_px"]), float(row["exit_px"])
        if entry <= 0:
            return None
        direction = 1 if str(row.get("side", "")).upper() in ("LONG", "BUY", "1") else -1
        return ((exit_ / entry - 1) * direction
                - float(row.get("fees") or 0)
                - float(row.get("funding") or 0)
                - float(row.get("slippage_bps") or 0) / 10000.0)
    except (KeyError, TypeError, ValueError):
        return None


def h119_rows(rows):
    """(closed_at, net) for H-119, chronologically sorted, unpriced rows dropped."""
    out = []
    for r in rows:
        if r.get("hypothesis_id") != HYPOTHESIS:
            continue
        net = net_ret(r)
        if net is None:
            continue
        out.append((str(r.get("closed_at") or r.get("created_at") or ""), net))
    return sorted(out)


def filter_taken(pairs, window=WINDOW):
    """Apply the pre-registered rule; returns [(closed_at, net)] of taken rows."""
    taken = []
    for i, (ts, net) in enumerate(pairs):
        past = [y for _, y in pairs[max(0, i - window):i]]
        if len(past) >= window and statistics.mean(past) < 0:
            continue
        taken.append((ts, net))
    return taken


def summarize(rets):
    n = len(rets)
    if n < 2:
        return {"n": n}
    mean = statistics.mean(rets)
    sd = statistics.stdev(rets)
    wins = sum(x for x in rets if x > 0)
    losses = -sum(x for x in rets if x < 0)
    eq = peak = 1.0
    mdd = 0.0
    for x in rets:
        eq *= 1 + x
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    return {
        "n": n,
        "mean_pct": round(mean * 100, 3),
        "t": round(mean / (sd / n ** 0.5), 2) if sd else 0.0,
        "pf": round(wins / losses, 3) if losses else None,
        "max_dd_pct": round(mdd * 100, 1),
    }


def gate_verdict(stats):
    if stats["n"] < GATE["min_n"]:
        return f"NOT_YET (n={stats['n']} < {GATE['min_n']})"
    fails = []
    if stats["mean_pct"] <= 0:
        fails.append("mean<=0")
    if stats["t"] < GATE["min_t"]:
        fails.append(f"t={stats['t']}<{GATE['min_t']}")
    if (stats["pf"] or 0) < GATE["min_pf"]:
        fails.append(f"pf={stats['pf']}<{GATE['min_pf']}")
    if stats["max_dd_pct"] < GATE["max_dd_pct"]:
        fails.append(f"dd={stats['max_dd_pct']}<{GATE['max_dd_pct']}")
    return "PASS" if not fails else "KILL: " + ", ".join(fails)


def forward_only(taken, start=FORWARD_START):
    """Rows closed at/after the pre-registration instant."""
    return [net for ts, net in taken if ts and ts >= start]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default="reports/forward_observations.jsonl")
    args = ap.parse_args()
    with open(args.ledger, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]
    pairs = h119_rows(rows)
    taken = filter_taken(pairs)
    forward = forward_only(taken)
    stats = summarize(forward)
    print(f"H-119 rows: {len(pairs)}  taken: {len(taken)}  forward-only: {len(forward)}")
    print(f"forward stats: {stats}")
    print(f"gate: {gate_verdict(stats)}")


if __name__ == "__main__":
    main()
