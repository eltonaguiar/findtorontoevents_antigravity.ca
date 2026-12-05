#!/usr/bin/env python3
"""Prove the winners: cost stress, freshness, and hub-schema evidence export."""
import os, sys, json, csv, datetime
import pandas as pd
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candidates as C
from engine import summarize, Trade

OUT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                     "data", "cache", "ooshunt")

WINNERS = [
    ("EQUITY", "R2_best_six_months", C.r2_best_six, 30),
    ("CRYPTO", "R18_crypto_monthly_rp_mom", C.r18_crypto_monthly_rp_mom, 40),
    ("MEMECOIN", "R13_meme_rev", C.r13_meme_rev, 40),
]
STRESS_MULT = [1.0, 2.0, 4.0]

def trades_at_cost(trades, base_cost, mult):
    cost_bps = base_cost * mult
    return [Trade(t.symbol, t.side, t.entry_dt, t.exit_dt, t.entry_px, t.exit_px,
                  cost_bps, t.rule) for t in trades]

report = []
report.append("# Winner proof — OOS hunt 2026-12-04")
report.append("")
report.append("## Data freshness (last cached bar per class)")
fresh = {}
for cls in ["EQUITY","ETF","FOREX","COMMODITY","BOND","FUTURES","CRYPTO","MEMECOIN"]:
    d = os.path.join(CACHE, cls)
    if not os.path.isdir(d): continue
    last = None
    for fn in os.listdir(d):
        if not fn.endswith(".csv"): continue
        df = pd.read_csv(os.path.join(d, fn), usecols=["Date"])
        last = max(last, df["Date"].iloc[-1]) if last else df["Date"].iloc[-1]
    fresh[cls] = last
    report.append(f"- {cls}: last bar {last}")
report.append("")

for cls, rid, fn, base_cost in WINNERS:
    trades = fn()
    s = summarize(trades)
    report.append(f"## {rid} ({cls})")
    report.append(f"- base cost {base_cost} bps rt; trades {s['n']}; mean_net {s['mean_net']:.3f}%; "
                  f"t {s['t']:.2f}; PF {s['pf']:.2f}; WR {s['wr']:.1f}%; "
                  f"window {min(t.entry_dt for t in trades).date()} -> {max(t.exit_dt for t in trades).date()}")
    for mult in STRESS_MULT:
        s2 = summarize(trades_at_cost(trades, base_cost, mult))
        report.append(f"  cost x{mult:.0f}: mean_net {s2['mean_net']:.3f}% t {s2['t']:.2f} PF {s2['pf']:.2f} "
                      f"WR {s2['wr']:.1f}% (n {s2['n']})")
    # evidence export
    ev_rows = []
    for t in trades:
        ev_rows.append({
            "symbol": t.symbol, "side": t.side,
            "entry_utc": t.entry_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "exit_utc": t.exit_dt.strftime("%Y-%m-%dT%H:%M:%S"),
            "entry_px": round(t.entry_px, 6), "exit_px": round(t.exit_px, 6),
            "gross_pct": round(t.gross_pct, 4), "net_pct": round(t.net_pct, 4),
            "hold_days": t.hold_days, "cost_bps_rt": base_cost, "rule": rid,
        })
    with open(os.path.join(OUT, f"evidence_{rid}.jsonl"), "w", encoding="utf-8") as f:
        for r in ev_rows:
            f.write(json.dumps(r) + "\n")
    report.append(f"  evidence rows written: evidence_{rid}.jsonl ({len(ev_rows)} trades)")
    report.append("")

open(os.path.join(OUT, "winner_proof.md"), "w", encoding="utf-8").write("\n".join(report) + "\n")
print("\n".join(report))
