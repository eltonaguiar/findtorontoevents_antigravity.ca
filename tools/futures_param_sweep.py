#!/usr/bin/env python3
"""Parameter sweep for FUTURES trend_vol_filter (FU-06) variations.

Tests multiple parameter combinations on continuous futures series.
Outputs best variant by t-statistic, then profit factor, then n.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from itertools import product

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The continuous-contract cache is a LOCAL artefact: data/cache/futures_roll/ is
# untracked and the scheduled exploration workflow never builds it (it fetches
# data/cache/hub_scan/<SYM>_F_1d.csv only). In CI the directory is therefore
# empty, every variant traded zero bars, and the script still wrote a zero-trade
# submission over a published one - which emptied FU-06-V1 (n 151 -> 0) and tripped
# the fail-closed panel-freshness gate, freezing the whole board. Inputs that are
# absent must produce a named SKIP that leaves the published artefacts untouched,
# never a zero row. Overrides exist so the guard is testable on a temp cache.
CACHE = os.environ.get("FUTURES_PARAM_SWEEP_CACHE") or os.path.join(ROOT, "data", "cache", "futures_roll")
OUT_ROOT = os.environ.get("FUTURES_PARAM_SWEEP_ROOT") or ROOT
SYMS = ["CL", "GC", "HG", "NG"]  # ES/NQ not available locally
COST_BPS = 6
MIN_BARS = 250


def load(sym):
    p = os.path.join(CACHE, f"{sym}_CONT_1d.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[~df.index.duplicated(keep="last")]
    cols = {c.lower(): c for c in df.columns}
    df = df[[cols["open"], cols["high"], cols["low"], cols["close"], cols["volume"]]].astype(float).dropna()
    df.columns = ["open", "high", "low", "close", "volume"]
    return df


def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def trade(sym, side, i, entry_px, j, exit_px, reason, df):
    gross = (exit_px / entry_px - 1) * 100 * (1 if side == "LONG" else -1)
    net = gross - COST_BPS / 100.0
    return {
        "symbol": sym, "side": side,
        "signal_ts": str(df.index[i - 1].date()) if i > 0 else str(df.index[i].date()),
        "entry_ts": str(df.index[i].date()), "entry_px": round(float(entry_px), 6),
        "exit_ts": str(df.index[j].date()), "exit_px": round(float(exit_px), 6),
        "exit_reason": reason, "cost_bps_rt": COST_BPS,
        "gross_pct": round(gross, 4), "net_pct": round(net, 4), "tier": "BACKTEST",
    }


def trend_vol_filter(df, sym, sma_window=20, atr_pct_window=60, atr_pct_quantile=0.5,
                     hold=10, stop_mult=2.0, target_mult=4.0):
    """Long when close > SMA{sma_window} and ATR% <= quantile of rolling {atr_pct_window}.
    Exit: stop at stop_mult*ATR, target at target_mult*ATR, time at hold bars."""
    c = df["close"]
    sma = c.rolling(sma_window).mean()
    a = atr(df)
    atrp = a / c
    threshold = atrp.rolling(atr_pct_window).quantile(atr_pct_quantile)
    sig = (c > sma) & (atrp <= threshold)
    out, i = [], sma_window
    while i < len(df) - 1:
        if not bool(sig.iloc[i]):
            i += 1
            continue
        j0 = i + 1
        entry = df["open"].iloc[j0]
        stop, tgt = entry - stop_mult * a.iloc[i], entry + target_mult * a.iloc[i]
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + hold, len(df))):
            hi, lo = df["high"].iloc[k], df["low"].iloc[k]
            if lo <= stop:
                exit_px, reason, j = stop, "STOP", k
                break
            if hi >= tgt:
                exit_px, reason, j = tgt, "TARGET", k
                break
        if exit_px is None:
            j = min(j0 + hold - 1, len(df) - 1)
            exit_px, reason = df["close"].iloc[j], "TIME"
        out.append(trade(sym, "LONG", j0, entry, j, exit_px, reason, df))
        i = j + 1
    return out


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n < 2:
        return {"n": n, "mean_net_pct": round(sum(nets)/n, 4) if n else None,
                "t": None, "pf": None, "wr": None}
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1)
    t = mean / ((var / n) ** 0.5) if var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "wr": round(100 * sum(1 for x in nets if x > 0) / n, 1)}


def run_variant(params):
    """Run a single parameter combination across all symbols."""
    all_trades = []
    for s in SYMS:
        d = load(s)
        if d is None or len(d) < 250:
            continue
        trades = trend_vol_filter(d, s + "=F", **params)
        all_trades.extend(trades)
    return stats(all_trades), all_trades


# Parameter grid
PARAM_GRID = {
    "sma_window": [20, 50],
    "atr_pct_window": [60],
    "atr_pct_quantile": [0.3, 0.5, 0.7],
    "hold": [5, 10, 20],
    "stop_mult": [1.5, 2.0, 3.0],
    "target_mult": [3.0, 4.0, 6.0],
}

# Filter: only test combinations where stop_mult < target_mult (sensible R:R)
keys, values = zip(*PARAM_GRID.items())
variants = []
for combo in product(*values):
    p = dict(zip(keys, combo))
    if p["stop_mult"] < p["target_mult"]:
        variants.append(p)

print(f"Testing {len(variants)} parameter combinations across {len(SYMS)} symbols...")
print(f"Cache dir: {CACHE} (exists={os.path.isdir(CACHE)})")

frames = {s: load(s) for s in SYMS}
frames = {s: d for s, d in frames.items() if d is not None and len(d) > MIN_BARS}
print(f"Loaded symbols: {list(frames.keys())}")
if not frames:
    # No input is a DATA BLOCK, not a zero-trade signal: writing the submission
    # would publish an empty ledger over a live row.
    print(
        "SKIP: no futures series under "
        f"{CACHE} with more than {MIN_BARS} bars; leaving "
        "research/theory_lab/futures_param_sweep.json and the FU-06-V1 submission untouched. "
        "The scheduled workflow fetches data/cache/hub_scan/<SYM>_F_1d.csv, not this cache."
    )
    raise SystemExit(0)

results = []
for i, params in enumerate(variants):
    st, trades = run_variant(params)
    st["params"] = params
    st["trades"] = trades  # keep for best variant
    results.append(st)
    if i % 20 == 0:
        print(f"  [{i}/{len(variants)}] {params} -> n={st['n']} mean={st['mean_net_pct']} t={st['t']} pf={st['pf']}")

# Sort by: t-stat (desc), then PF (desc), then n (desc)
results.sort(key=lambda r: (
    r["t"] if r["t"] is not None else -999,
    r["pf"] if r["pf"] is not None else -999,
    r["n"]
), reverse=True)

def _f(v, spec):
    """Format a metric, or print the absence.

    A variant that never traded has mean/t/pf/wr == None, and formatting None with
    a float spec raises TypeError - which killed this script before it wrote
    research/theory_lab/futures_param_sweep.json, so the artefact the FU-06-V1
    submission cites as its source_doc could never exist.
    """
    return format(v, spec) if v is not None else "---"


print("\n=== TOP 10 VARIANTS ===")
for i, r in enumerate(results[:10]):
    p = r["params"]
    print(f"#{i+1}: n={r['n']:4d} mean={_f(r['mean_net_pct'], '+.4f')}% t={_f(r['t'], '>6')} "
          f"pf={_f(r['pf'], '>5')} wr={_f(r['wr'], '>5')}%")
    print(f"     sma={p['sma_window']} atr_q={p['atr_pct_quantile']} hold={p['hold']} "
          f"stop={p['stop_mult']}x tgt={p['target_mult']}x")

# Save best variant details
best = results[0]
if not best.get("trades") or not best.get("n"):
    # Same rule as the empty-cache guard: a variant that never traded is not a
    # result. Writing it would replace a published 151-trade ledger with an empty
    # one and (correctly) trip the panel-freshness gate, freezing the board.
    print(
        "SKIP: every variant produced 0 trades from "
        f"{list(frames.keys())}; leaving the published sweep and FU-06-V1 submission untouched."
    )
    raise SystemExit(0)
print(f"\n=== BEST VARIANT ===")
print(f"Params: {best['params']}")
print(f"Stats: n={best['n']} mean={_f(best['mean_net_pct'], '+.4f')}% t={_f(best['t'], '')} "
      f"pf={_f(best['pf'], '')} wr={_f(best['wr'], '')}%")

# Write sweep results
OUT = os.path.join(OUT_ROOT, "research", "theory_lab", "futures_param_sweep.json")
doc = {
    "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    "base_rule": "trend_vol_filter",
    "cost_bps_rt": COST_BPS,
    "symbols": [s + "=F" for s in frames],
    "variants_tested": len(variants),
    "top_10": [
        {
            "rank": i+1,
            "params": r["params"],
            "stats": {k: v for k, v in r.items() if k != "trades"}
        }
        for i, r in enumerate(results[:10])
    ],
    "best": {
        "params": best["params"],
        "stats": {k: v for k, v in best.items() if k != "trades"},
        "trades": best["trades"][:50]  # sample
    }
}
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as fh:
    json.dump(doc, fh, indent=1)
print(f"\nWrote {OUT}")

# Also write best variant as a strategy submission
best_params = best["params"]
submission = {
    "agent": "buffy",
    "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    "protocol": "strategy-record/v1",
    "strategies": [{
        "id": "FU-06-V1",
        "name": "trend_vol_filter_optimized",
        "asset_class": "FUTURES",
        "side": "LONG",
        "status": "ACCUMULATING",
        "rule": f"Long when close > SMA{best_params['sma_window']} and ATR% <= {int(best_params['atr_pct_quantile']*100)}th pctl ({best_params['atr_pct_window']}d); stop {best_params['stop_mult']}xATR, target {best_params['target_mult']}xATR, hold {best_params['hold']}d",
        "data_source": "data/cache/futures_roll (continuous daily)",
        "data_kind": "BACKTEST-DAILY",
        "cost_bps_rt": COST_BPS,
        "hold": f"{best_params['hold']}d",
        "required_n": 100,
        "falsifier": "mean net <= 0 at n>=100",
        "evidence": {
            "n": best["n"],
            "mean_net_pct": best["mean_net_pct"],
            "t": best["t"],
            "pf": best["pf"],
            "window": (f"{min(t['entry_ts'] for t in best['trades'])}..{max(t['exit_ts'] for t in best['trades'])}"
                       if best["trades"] else "n/a (no trades)"),
            "universe": [s + "=F" for s in frames],
            "trades": best["trades"]
        },
        "code_path": "tools/futures_param_sweep.py",
        "source_doc": "research/theory_lab/futures_param_sweep.json",
        "bucket": "FUTURES",
        "last_marked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }]
}
SUB_DIR = os.path.join(OUT_ROOT, "docs", "strategy_hub", "submissions")
os.makedirs(SUB_DIR, exist_ok=True)
sub_path = os.path.join(SUB_DIR, "buffy_futures_optimized.json")
with open(sub_path, "w") as fh:
    json.dump(submission, fh, indent=2)
print(f"Wrote submission: {sub_path}")
