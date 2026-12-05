#!/usr/bin/env python3
"""market_neutral_explorer.py — round two: constructions whose benchmark is cash.

Round one (strategy_explorer.py) tested 24 long-only families x 7 classes: every
survivor was beta-dominant because a long-only rule in a bull window cannot beat
holding the asset. This module tests the constructions where the honest
benchmark is cash instead:

  pairs_zfade          log-ratio z-score fade on same-class pairs (A/B)
  xsection_momentum    long strongest / short weakest of the basket, 21d rebalance
  regime_gated_trend   long-only trend, but only in a calm regime (VIX gate)

For market-neutral rules the G8 selection-alpha gate reduces to the net CI
itself (benchmark leg = 0), so the same audit3 gates apply unchanged: block
bootstrap CI, DSR with the full search space, split-half, concentration.

Entries fill at the NEXT bar's open per leg; both legs pay cost. A pair trade's
P&L is the dollar-neutral sum of the two legs (long 50%, short 50%).

Usage
-----
  python3 tools/market_neutral_explorer.py --dry-run
  python3 tools/market_neutral_explorer.py

Output: research/theory_lab/market_neutral_ledger.json
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CACHE = ROOT / "data" / "cache" / "hub_scan"
try:
    from panel_paths import panel_file
except ImportError:  # direct-run fallback
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    from panel_paths import panel_file
OUT = ROOT / "research" / "theory_lab" / "market_neutral_ledger.json"

from alpha_engine.audit3_tribunal import (  # noqa: E402
    bootstrap_mean_ci, deflated_sharpe, split_half_ok, profit_factor,
    GLOBAL_TRIAL_FLOOR, DSR_THRESHOLD, MAX_SYMBOL_SHARE,
)

PAIRS = {
    "ETF": [("SPY", "QQQ"), ("GLD", "TLT"), ("IWM", "SPY"), ("HYG", "LQD")],
    "EQUITY": [("AAPL", "MSFT"), ("NVDA", "QQQ")],
    "CRYPTO": [("BTC-USD", "ETH-USD"), ("ETH-USD", "SOL-USD")],
    "COMMODITY": [("GC=F", "SI=F"), ("CL=F", "NG=F")],
    "FOREX": [("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "USDJPY=X")],
    "BOND": [("TLT", "IEF"), ("HYG", "LQD")],
    "FUTURES": [("ES=F", "NQ=F"), ("CL=F", "GC=F")],
}
BASKETS = {
    "ETF": ["SPY", "QQQ", "IWM", "TLT", "GLD"],
    "EQUITY": ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"],
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "COMMODITY": ["GC=F", "CL=F", "SI=F", "HG=F", "NG=F"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"],
    "BOND": ["TLT", "IEF", "HYG", "LQD", "SHY"],
    "FUTURES": ["ES=F", "NQ=F", "CL=F", "GC=F"],
}
COST_BPS = {"CRYPTO": 15, "EQUITY": 10, "ETF": 8, "FOREX": 5,
            "COMMODITY": 12, "BOND": 8, "FUTURES": 10}
def _vix_path():
    p = panel_file("VIX")
    return p if p else str(CACHE / "VIX_1d.csv")


def load(sym):
    p = panel_file(sym)
    path = __import__("pathlib").Path(p) if p else None
    if path is None or not path.exists():
        return None
    rows = []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append({"d": r["Date"][:10], "o": float(r["open"]),
                             "h": float(r["high"]), "l": float(r["low"]),
                             "c": float(r["close"]), "v": float(r.get("volume") or 0)})
            except (KeyError, ValueError):
                continue
    return rows


def align(a, b):
    """Aligned closes on common dates: [(date, open_a, close_a, open_b, close_b)]."""
    mb = {r["d"]: r for r in b}
    out = []
    for r in a:
        o = mb.get(r["d"])
        if o:
            out.append((r["d"], r["o"], r["c"], o["o"], o["c"]))
    return out


def zscore(vals):
    m = statistics.mean(vals)
    sd = statistics.pstdev(vals)
    return (vals[-1] - m) / sd if sd else 0.0


def trade(sym, entry, exit_px, cost_bps, ts_in, ts_out, kind):
    gross = (exit_px / entry - 1.0) * 100.0
    return {"symbol": sym, "kind": kind, "entry_ts": ts_in, "exit_ts": ts_out,
            "gross_pct": round(gross, 4),
            "net_pct": round(gross - cost_bps / 100.0, 4)}


# ------------------------------------------------------------------- pairs
def pairs_zfade(a_rows, b_rows, a_sym, b_sym, cost_bps, window=60, z_in=2.0,
                z_out=0.5, hold=20):
    pair = align(a_rows, b_rows)
    if len(pair) < window + 10:
        return []
    trs = []
    i = window
    while i < len(pair) - 1:
        ratios = [pair[k][2] / pair[k][4] for k in range(i - window + 1, i + 1)]
        z = zscore(ratios)
        if abs(z) < z_in:
            i += 1
            continue
        # z high -> A rich vs B -> short A, long B
        side_a = -1 if z > 0 else 1
        entry_a, entry_b = pair[i + 1][1], pair[i + 1][3]
        j = min(i + hold, len(pair) - 1)
        exit_i = j
        for k in range(i + 1, min(i + hold, len(pair) - 1) + 1):
            rr = [pair[m][2] / pair[m][4] for m in range(k - window + 1, k + 1)]
            if abs(zscore(rr)) < z_out:
                exit_i = k
                break
        exit_a, exit_b = pair[exit_i][2], pair[exit_i][4]
        if not entry_a or not entry_b:
            i = exit_i + 1
            continue
        leg_a = side_a * (exit_a / entry_a - 1.0) * 100.0
        leg_b = -side_a * (exit_b / entry_b - 1.0) * 100.0
        gross = 0.5 * leg_a + 0.5 * leg_b
        trs.append({"symbol": "%s/%s" % (a_sym, b_sym), "kind": "pairs_zfade",
                    "side": "SHORT_A" if side_a < 0 else "LONG_A",
                    "entry_ts": pair[i + 1][0], "exit_ts": pair[exit_i][0],
                    "gross_pct": round(gross, 4),
                    "benchmark_leg_ret": 0.0,
                    "net_pct": round(gross - cost_bps / 100.0, 4)})
        i = exit_i + 1
    return trs


# ------------------------------------------------------ cross-section momentum
def xsection_momentum(series, cost_bps, look=126, hold=21):
    """Long the strongest / short the weakest of the basket every `hold` bars."""
    if len(series) < 3:
        return []
    syms = list(series)
    common = None
    for s in syms:
        days = {r["d"] for r in series[s]}
        common = days if common is None else (common & days)
    days = sorted(common or [])
    if len(days) < look + hold + 5:
        return []
    idx = {s: {r["d"]: r for r in series[s]} for s in syms}
    trs = []
    i = look
    while i < len(days) - hold - 1:
        rets = {}
        for s in syms:
            p0 = idx[s][days[i - look]]["c"]
            p1 = idx[s][days[i]]["c"]
            if p0:
                rets[s] = p1 / p0 - 1
        if len(rets) >= 3:
            ranked = sorted(rets, key=rets.get)
            lo, hi = ranked[0], ranked[-1]
            e_hi, e_lo = idx[hi][days[i + 1]]["o"], idx[lo][days[i + 1]]["o"]
            x_hi, x_lo = idx[hi][days[i + hold]]["c"], idx[lo][days[i + hold]]["c"]
            if all((e_hi, e_lo, x_hi, x_lo)):
                gross = 0.5 * ((x_hi / e_hi - 1) + -(x_lo / e_lo - 1)) * 100
                trs.append({"symbol": "%s+%s-%s" % ("LS", hi, lo),
                            "kind": "xsection_momentum", "side": "LONG_SHORT",
                            "entry_ts": days[i + 1], "exit_ts": days[i + hold],
                            "gross_pct": round(gross, 4),
                            "benchmark_leg_ret": 0.0,
                            "net_pct": round(gross - 2 * cost_bps / 100.0, 4)})
        i += hold
    return trs


# --------------------------------------------------------- regime-gated trend
def regime_gated_trend(rows, vix_rows, cost_bps, hold=21, vix_max=20.0):
    vix = {r["d"]: r["c"] for r in vix_rows}
    closes = [r["c"] for r in rows]
    trs = []
    i = 200
    while i < len(rows) - hold - 1:
        s200 = sum(closes[i - 199:i + 1]) / 200
        s200p = sum(closes[i - 219:i - 19]) / 200 if i >= 220 else s200
        v = vix.get(rows[i]["d"])
        if closes[i] > s200 and s200 > s200p and v is not None and v < vix_max:
            entry = rows[i + 1]["o"]
            exit_i = min(i + hold, len(rows) - 1)
            exit_px = rows[exit_i]["c"]
            if entry:
                gross = (exit_px / entry - 1.0) * 100.0
                trs.append({"symbol": rows[0].get("sym", "x"), "kind": "regime_gated_trend",
                            "side": "LONG", "entry_ts": rows[i + 1]["d"],
                            "exit_ts": rows[exit_i]["d"], "gross_pct": round(gross, 4),
                            "benchmark_leg_ret": round((exit_px / entry - 1.0), 8),
                            "net_pct": round(gross - cost_bps / 100.0, 4)})
            i = exit_i + 1
            continue
        i += 1
    return trs


def gate(trs, n_trials):
    nets = [t["net_pct"] for t in trs]
    n = len(nets)
    if n < 20:
        return {"verdict": "INSUFFICIENT_N", "n": n}
    boot = bootstrap_mean_ci(nets, n_boot=2000, seed=42, block=True)
    dsr = deflated_sharpe(nets, n_trials)
    split_ok, split_info = split_half_ok(nets)
    syms = [t["symbol"] for t in trs]
    max_sym = max(syms.count(s) for s in set(syms)) / n
    excess = [t["net_pct"] - (t.get("benchmark_leg_ret") or 0.0) * 100.0 for t in trs]
    ex = bootstrap_mean_ci(excess, n_boot=2000, seed=42, block=True)
    dsr_val = dsr["dsr"] if dsr else None
    verdict = "WEAK"
    if n >= 100 and boot["ci_lo"] and boot["ci_lo"] > 0 and dsr_val and dsr_val >= DSR_THRESHOLD \
            and split_ok and max_sym <= MAX_SYMBOL_SHARE and ex["ci_lo"] and ex["ci_lo"] > 0:
        verdict = "PROVEN_T2"
    elif n >= 30 and boot["ci_lo"] and boot["ci_lo"] > 0 and dsr_val and dsr_val >= 0.5 \
            and ex["ci_lo"] and ex["ci_lo"] > 0:
        verdict = "CANDIDATE"
    elif n >= 30 and boot["ci_lo"] and boot["ci_lo"] > 0 and dsr_val and dsr_val >= 0.5:
        verdict = "BETA_DOMINANT"
    return {"verdict": verdict, "n": n, "mean": boot["mean"], "ci_lo": boot["ci_lo"],
            "ci_hi": boot["ci_hi"], "excess_ci_lo": ex["ci_lo"], "dsr": dsr_val,
            "split_ok": split_ok, "max_symbol_share": round(max_sym, 3), **split_info}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    cache = {}

    def get(sym):
        if sym not in cache:
            cache[sym] = load(sym)
        return cache[sym]

    vix = get("VIX") or []
    results = {}
    n_variants = len(PAIRS) + len(BASKETS) * 2
    n_trials = max(GLOBAL_TRIAL_FLOOR, n_variants)

    for cls in PAIRS:
        cohort = []
        for a, b in PAIRS[cls]:
            ra, rb = get(a), get(b)
            if ra and rb:
                cohort.extend(pairs_zfade(ra, rb, a, b, COST_BPS[cls]))
        if cohort:
            results["pairs_zfade|" + cls] = {"family": "pairs_zfade",
                                            "asset_class": cls, **gate(cohort, n_trials)}
        series = {s: get(s) for s in BASKETS[cls] if get(s)}
        if len(series) >= 3:
            xs = xsection_momentum(series, COST_BPS[cls])
            if xs:
                results["xsection_momentum|" + cls] = {
                    "family": "xsection_momentum", "asset_class": cls,
                    **gate(xs, n_trials)}
        if vix:
            rg = []
            for s in BASKETS[cls]:
                rows = get(s)
                if rows:
                    rg.extend(regime_gated_trend(rows, vix, COST_BPS[cls]))
            if rg:
                results["regime_gated_trend|" + cls] = {
                    "family": "regime_gated_trend", "asset_class": cls,
                    **gate(rg, n_trials)}

    ranked = sorted(results.values(), key=lambda c: -(c.get("dsr") or 0))
    print("\n%-24s %-10s %5s %8s %8s %8s %7s %5s %-12s"
          % ("family", "class", "n", "mean%", "ci_lo", "ex_lo", "dsr", "split", "verdict"))
    for c in ranked:
        print("%-24s %-10s %5d %+8.3f %+8.3f %+8.3f %7.3f %5s %-12s"
              % (c["family"], c["asset_class"], c["n"], c.get("mean") or 0,
                 c.get("ci_lo") or 0, c.get("excess_ci_lo") or 0,
                 c.get("dsr") or 0, c.get("split_ok"), c["verdict"]))
    wins = [c for c in ranked if c["verdict"] in ("CANDIDATE", "PROVEN_T2")]
    print("\n%d market-neutral cell(s) at CANDIDATE+ out of %d (n_trials=%d)"
          % (len(wins), len(results), n_trials))

    if args.dry_run:
        return 0
    ledger = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
              "note": ("Market-neutral round: benchmark is cash, not the asset. "
                       "BACKTEST tier only."),
              "n_variants": len(results), "n_trials": n_trials,
              "cells": results,
              "winners": [c["family"] + "|" + c["asset_class"] for c in wins]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(OUT) + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(ledger, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, OUT)
    print("wrote", OUT.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
