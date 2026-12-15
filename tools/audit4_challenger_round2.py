"""First challenger round for BOND, MEMECOIN and PENNY_STOCK (2026-12-15).

Section 03 of /audit4 tested five classes with three rules and declared its bars
before the run. This script asks the same three questions of the three classes
that had never been challenged, with the same conventions:

  rules        MA 50/200 cross, Keltner 20 (EMA20 + 2xATR20) breakout, Donchian 20
  bars         daily, adjusted, from 2016-01-01
  fill         signal on the close of bar t, fill at the OPEN of bar t+1
  split        60/40 chronological by entry date (the one section 03 uses)
  cost         per-class round trip, plus a uniform 5 bps column for comparison
  pass line    declared before the run: OOS PF > 1.2, OOS n >= 100,
               bootstrap 95% CI on the OOS mean excludes zero

The purpose is coverage, not edge-hunting. If a class fails, it parks; no rule
here may be tuned afterwards. PENNY_STOCK is expected to end under-powered: a
sub-$5 universe has few liquid names and short history, and the honest verdict in
that case is NO_TEST, not a number.

Usage:
    python tools/audit4_challenger_round2.py [--out path.json]
Exit codes: 0 written, 2 no data.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.asset_class_canon import canonical_class  # noqa: E402

OUT = ROOT / "audit_dashboard" / "data" / "audit4_challenger_round2.json"

CLASSES = [
    ("BOND", ["TLT", "IEF", "LQD", "HYG", "BND", "AGG", "TIP", "MUB"], 5.0),
    ("MEMECOIN", ["DOGE-USD", "SHIB-USD", "PEPE-USD", "BONK-USD", "WIF-USD", "FLOKI-USD"], 40.0),
    # Every name must still trade under $5 at run time; the filter below enforces
    # it and records what it dropped, so "penny" is a property of the data and
    # not of the label.
    ("PENNY_STOCK", ["SNDL", "LCID", "GPRO", "NOK", "PLUG", "RIG", "MARA", "SIRI"], 50.0),
]

START = "2016-01-01"
UNIFORM_COST_BP = 5.0
MIN_OOS_N = 100
PF_BAR = 1.2
MIN_OOS_N_TEST = 30  # below this we report NO_TEST, not a verdict


def fetch(symbols: List[str]) -> Dict[str, pd.DataFrame]:
    import yfinance as yf

    data = yf.download(symbols, start=START, progress=False, auto_adjust=True,
                       group_by="ticker", threads=True)
    out: Dict[str, pd.DataFrame] = {}
    for sym in symbols:
        try:
            sub = data[sym] if isinstance(data.columns, pd.MultiIndex) else data
        except KeyError:
            continue
        sub = sub.dropna(subset=["Open", "Close"])
        if len(sub) > 300:
            out[sym] = sub
    return out


def drop_above_price(bars: Dict[str, pd.DataFrame], ceiling: float) -> tuple:
    """Keep only names whose latest close is under `ceiling`. Returns (kept, dropped)."""
    kept, dropped = {}, []
    for sym, df in bars.items():
        last = float(df["Close"].iloc[-1])
        if last < ceiling:
            kept[sym] = df
        else:
            dropped.append({"symbol": sym, "last_close": round(last, 2)})
    return kept, dropped


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    prev_close = df["Close"].shift(1)
    tr = pd.concat([
        df["High"] - df["Low"],
        (df["High"] - prev_close).abs(),
        (df["Low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def signals(df: pd.DataFrame, rule: str) -> pd.Series:
    """1 while the rule wants to be long, 0 otherwise. Uses closes only."""
    c = df["Close"]
    if rule == "MA50200":
        return (c.rolling(50).mean() > c.rolling(200).mean()).astype(float)
    if rule == "KELT":
        ema = c.ewm(span=20, adjust=False).mean()
        upper = ema + 2.0 * atr(df, 20)
        state, out = 0.0, []
        for i in range(len(c)):
            px, up, mid = c.iloc[i], upper.iloc[i], ema.iloc[i]
            if math.isnan(up) or math.isnan(mid):
                out.append(0.0)
                continue
            if state == 0 and px > up:
                state = 1.0
            elif state == 1 and px < mid:
                state = 0.0
            out.append(state)
        return pd.Series(out, index=c.index)
    if rule == "DONCH20":
        hi = df["High"].rolling(20).max().shift(1)
        lo = df["Low"].rolling(10).min().shift(1)
        state, out = 0.0, []
        for i in range(len(c)):
            px, h, l = c.iloc[i], hi.iloc[i], lo.iloc[i]
            if math.isnan(h) or math.isnan(l):
                out.append(0.0)
                continue
            if state == 0 and px > h:
                state = 1.0
            elif state == 1 and px < l:
                state = 0.0
            out.append(state)
        return pd.Series(out, index=c.index)
    raise ValueError(rule)


def trades(df: pd.DataFrame, rule: str) -> List[dict]:
    """Round trips filled at the next bar's open."""
    sig = signals(df, rule)
    open_ = df["Open"]
    idx = df.index
    out: List[dict] = []
    entry_i: Optional[int] = None
    for i in range(1, len(df) - 1):
        want = sig.iloc[i - 1] > 0          # decided on the previous close
        holding = entry_i is not None
        if want and not holding:
            entry_i = i                      # fill at today's open
        elif holding and not want:
            entry_px, exit_px = open_.iloc[entry_i], open_.iloc[i]
            if entry_px > 0:
                out.append({"entry_date": idx[entry_i], "exit_date": idx[i],
                            "gross_pct": float(exit_px / entry_px - 1.0) * 100.0})
            entry_i = None
    return out


def pf_and_wr(pnls: List[float]) -> tuple:
    gains = sum(p for p in pnls if p > 0)
    losses = -sum(p for p in pnls if p < 0)
    pf = (gains / losses) if losses > 0 else (float("inf") if gains > 0 else 0.0)
    wr = 100.0 * sum(1 for p in pnls if p > 0) / len(pnls) if pnls else 0.0
    return pf, wr


def block_ci(x: np.ndarray, block: int = 5, draws: int = 2000, seed: int = 11) -> tuple:
    x = x[np.isfinite(x)]
    if len(x) < MIN_OOS_N_TEST:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(len(x) / block))
    means = np.empty(draws)
    for j in range(draws):
        starts = rng.integers(0, len(x), nb)
        pick = np.concatenate([(np.arange(s, s + block) % len(x)) for s in starts])[:len(x)]
        means[j] = x[pick].mean()
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def summarise(pnls: List[float]) -> dict:
    pf, wr = pf_and_wr(pnls)
    mean = float(np.mean(pnls)) if pnls else 0.0
    lo, hi = block_ci(np.array(pnls, dtype=float))
    return {"n": len(pnls), "wr_pct": round(wr, 1), "pf": round(pf, 3),
            "mean_pct": round(mean, 3),
            "ci95": [None if math.isnan(lo) else round(lo, 3),
                     None if math.isnan(hi) else round(hi, 3)]}


def evaluate_class(cls: str, bars: Dict[str, pd.DataFrame], cost_bp: float) -> dict:
    rows, all_trades = [], []
    for rule in ("MA50200", "KELT", "DONCH20"):
        per_rule = []
        for sym, df in bars.items():
            for t in trades(df, rule):
                t["symbol"], t["rule"] = sym, rule
                per_rule.append(t)
        per_rule.sort(key=lambda t: t["entry_date"])
        all_trades.extend(per_rule)
        if not per_rule:
            rows.append({"rule": rule, "n": 0, "status": "NO_TRADES"})
            continue
        split = int(len(per_rule) * 0.6)
        oos = per_rule[split:]
        for t in per_rule:
            t["_oos"] = t in oos
        net_cost = [t["gross_pct"] - cost_bp / 100.0 for t in oos]
        net_uniform = [t["gross_pct"] - UNIFORM_COST_BP / 100.0 for t in oos]
        s = summarise(net_cost)
        u = summarise(net_uniform)
        lo = s["ci95"][0]
        passed = bool(s["n"] >= MIN_OOS_N and s["pf"] > PF_BAR and lo is not None and lo > 0)
        if s["n"] < MIN_OOS_N_TEST:
            status = "NO_TEST"
        elif passed:
            status = "PASS"
        else:
            status = "FAIL"
        rows.append({"rule": rule, "n": len(per_rule), **s,
                     "uniform_5bp": {"pf": u["pf"], "mean_pct": u["mean_pct"],
                                     "ci95": u["ci95"]},
                     "status": status})
    # class-level pooled reading, gross of costs (shown, never used as a verdict)
    pooled = summarise([t["gross_pct"] for t in all_trades])
    best = None
    scored = [r for r in rows if r.get("status") in ("PASS", "FAIL")]
    if scored:
        best = max(scored, key=lambda r: r["pf"])
    return {
        "class": cls,
        "cost_bp": cost_bp,
        "symbols": sorted(bars),
        "n_symbols": len(bars),
        "n_trades_gross": len(all_trades),
        "pooled_gross": pooled,
        "cells": rows,
        "best_cell": (best or {}).get("rule"),
        "best_pf": (best or {}).get("pf"),
        "status": ("NO_TEST" if not scored else
                   ("PASS" if any(r["status"] == "PASS" for r in scored) else "FAIL")),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    result = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "round": "audit4 challenger round 2 — BOND, MEMECOIN, PENNY_STOCK",
        "convention": (
            "daily adjusted bars from 2016-01-01; signal on the close of bar t, fill at the "
            "OPEN of bar t+1; 60/40 chronological split by entry date (the section 03 "
            "convention, declared here so it is not a fourth one); trailing round-trip cost "
            "per class plus a uniform 5 bps column; stationary block bootstrap, block 5, "
            "2000 draws, seed 11"
        ),
        "pass_line": "OOS PF > 1.2 and OOS n >= 100 and bootstrap 95% CI on the OOS mean excludes zero",
        "pf_bar": PF_BAR,
        "min_oos_n": MIN_OOS_N,
        "uniform_cost_bp": UNIFORM_COST_BP,
        "by_class": {},
    }

    for cls, symbols, cost in CLASSES:
        cls = canonical_class(cls)
        print(f"[round2] fetching {cls}: {len(symbols)} symbols", flush=True)
        bars = fetch(symbols)
        dropped: List[dict] = []
        if cls == "PENNY_STOCK":
            bars, dropped = drop_above_price(bars, 5.0)
        if not bars:
            result["by_class"][cls] = {"class": cls, "status": "NO_DATA",
                                       "reason": "no series with >300 daily bars"}
            continue
        result["by_class"][cls] = evaluate_class(cls, bars, cost)
        b = result["by_class"][cls]
        if dropped:
            b["dropped_above_5_usd"] = dropped
        print(f"[round2]   {cls}: {b['n_symbols']} symbols, {b['n_trades_gross']} trades, "
              f"status {b['status']}", flush=True)

    Path(args.out).write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"[round2] wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
