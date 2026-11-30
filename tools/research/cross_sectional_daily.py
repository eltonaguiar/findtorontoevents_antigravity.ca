#!/usr/bin/env python3
"""Daily cross-sectional momentum/reversal, crypto and equities, long history.

The 4h cross-section (crypto_cross_sectional.py) had ~zero *gross* edge — its negative
net was pure cost. This runs the same book at daily horizons where the classic 1–3 month
cross-sectional anomaly lives, on the long-history panels:
  CRYPTO   data/cache/longpanel/*-USD_1d.csv   (2018+)
  STOCKS   data/cache/stock_long/*_1d.csv      (survivorship-biased, stated)

Book: rank by trailing L-day return, long top third / short bottom third, hold H days,
rebalance every H days (non-overlapping). Costs: 20 bp crypto pair, 24 bp stocks pair.
Reported both net and GROSS, so "negative because of cost" and "negative because the
signal is reversed" can never be confused again.

Run: /usr/bin/python3 tools/research/cross_sectional_daily.py
Writes research/CROSS_SECTIONAL_DAILY_2026-11-30.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
PANEL = REPO_ROOT / "data/cache/longpanel"
STOCK = REPO_ROOT / "data/cache/stock_long"
OUT = REPO_ROOT / "research"

HORIZONS = (1, 5, 21)
LOOKBACKS = (5, 21, 63, 126)
COSTS = {"CRYPTO": 0.0020, "STOCKS": 0.0024}
MIN_SYMBOLS = 8


def load(dirpath: Path, pattern: str, min_bars: int) -> pd.DataFrame:
    cols = {}
    for f in sorted(dirpath.glob(pattern)):
        try:
            df = pd.read_csv(f, usecols=["Date", "Close"])
        except Exception:
            continue
        df["Date"] = pd.to_datetime(df["Date"], utc=True, errors="coerce")
        s = (df.dropna().drop_duplicates("Date").set_index("Date")["Close"]
               .sort_index().astype(float))
        if len(s) >= min_bars:
            cols[f.stem.split("_")[0]] = s
    return pd.DataFrame(cols).sort_index()


def stats(x: np.ndarray) -> dict:
    x = np.asarray([v for v in x if np.isfinite(v)], float)
    if len(x) < 10:
        return {"n": len(x), "mean_bp": None, "t": None}
    sd = x.std(ddof=1)
    return {"n": int(len(x)), "mean_bp": round(float(x.mean()) * 1e4, 2),
            "t": round(float(x.mean() / (sd / np.sqrt(len(x)))), 3) if sd > 0 else None,
            "hit": round(float((x > 0).mean()), 3)}


def run_book(px: pd.DataFrame, L: int, H: int, cost: float) -> dict:
    lp = np.log(px)
    sig = lp.diff(L).shift(1)                 # signal known at the rebalance close
    fwd = lp.shift(-H) - lp                   # forward H-day return
    idx = px.index
    rows = {"ls": [], "gross": [], "long": [], "universe": [], "long_excess": []}
    for i in range(0, len(idx) - H, H):       # non-overlapping rebalances
        t = idx[i]
        s = sig.loc[t].dropna()
        f = fwd.loc[t].reindex(s.index).dropna()
        s = s.reindex(f.index)
        if len(f) < MIN_SYMBOLS:
            continue
        lo, hi = s.quantile(1 / 3), s.quantile(2 / 3)
        top = f[s >= hi]
        bot = f[s <= lo]
        if len(top) < 3 or len(bot) < 3:
            continue
        g = float(top.mean() - bot.mean())
        rows["gross"].append(g)
        rows["ls"].append(g - cost)
        rows["long"].append(float(top.mean() - cost / 2))
        rows["universe"].append(float(f.mean()))
        rows["long_excess"].append(float(top.mean() - f.mean() - cost / 2))
    n = len(rows["ls"])
    if n < 20:
        return {"n": n, "insufficient": True}
    cut = int(n * 0.6)
    out = {}
    for k, v in rows.items():
        arr = np.array(v)
        out[k] = {"all": stats(arr), "is": stats(arr[:cut - 1]), "oos": stats(arr[cut:])}
    return out


def main() -> int:
    panels = {
        "CRYPTO": load(PANEL, "*-USD_1d.csv", 800),
        "STOCKS": load(STOCK, "*_1d.csv", 1500),
    }
    payload = {"task": "CROSS_SECTIONAL_DAILY",
               "generated_utc": datetime.now(timezone.utc).isoformat(),
               "design": {"horizons": HORIZONS, "lookbacks": LOOKBACKS,
                          "costs": COSTS, "split": "60/40 by rebalance, boundary purged",
                          "note": "gross is reported next to net so cost-driven losses are "
                                  "not mistaken for a reversed signal"},
               "panels": {}, "cells": []}
    for cls, px in panels.items():
        if px.empty:
            continue
        payload["panels"][cls] = {"symbols": int(px.shape[1]), "bars": int(len(px)),
                                  "first": str(px.index.min())[:10],
                                  "last": str(px.index.max())[:10]}
        print(f"\n=== {cls}: {px.shape[1]} symbols x {len(px)} days "
              f"({px.index.min():%Y-%m-%d}..{px.index.max():%Y-%m-%d}) ===")
        for H in HORIZONS:
            for L in LOOKBACKS:
                r = run_book(px, L, H, COSTS[cls])
                if r.get("insufficient"):
                    continue
                cell = {"class": cls, "lookback": L, "hold": H,
                        "ls_all": r["ls"]["all"], "ls_is": r["ls"]["is"], "ls_oos": r["ls"]["oos"],
                        "gross_all": r["gross"]["all"],
                        "long_excess_oos": r["long_excess"]["oos"]}
                payload["cells"].append(cell)
                print(f"  L{L:>3}d H{H:>2}d | gross {r['gross']['all']['mean_bp']:+7.2f}bp "
                      f"t{r['gross']['all']['t']:+6.2f} | net {r['ls']['all']['mean_bp']:+7.2f}bp "
                      f"t{r['ls']['all']['t']:+6.2f} | IS {r['ls']['is']['mean_bp']:+7.2f} "
                      f"OOS {r['ls']['oos']['mean_bp']:+7.2f} (t{r['ls']['oos']['t']:+5.2f}) "
                      f"n={r['ls']['all']['n']}")
    (OUT / "CROSS_SECTIONAL_DAILY_2026-11-30.json").write_text(
        json.dumps(payload, indent=2, default=str))
    # anything that clears the both-halves bar?
    passers = [c for c in payload["cells"]
               if c["ls_is"]["t"] is not None and c["ls_oos"]["t"] is not None
               and abs(c["ls_is"]["t"]) >= 2.8 and abs(c["ls_oos"]["t"]) >= 2.8
               and np.sign(c["ls_is"]["mean_bp"]) == np.sign(c["ls_oos"]["mean_bp"])]
    print(f"\ncells: {len(payload['cells'])} | clearing both-halves |t|>=2.8: {len(passers)}")
    for c in passers:
        print("  PASS:", c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
