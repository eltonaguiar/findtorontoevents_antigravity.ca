#!/usr/bin/env python3
"""Resolve and score live forecasts as new bars arrive.

Reads research/live_forecasts_2026-11-30.jsonl, fills in the outcome of every forecast
whose horizon bar now exists, and prints the hit rate, the calibration table and the
Brier score. Safe to run repeatedly (idempotent per forecast id).

Run: /usr/bin/python3 tools/research/monitor_forecasts.py
     /usr/bin/python3 tools/research/monitor_forecasts.py --watch 3600   # hourly re-check
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools/research"))
import predictability_matrix as pm  # noqa: E402

LEDGER = REPO_ROOT / "research/live_forecasts_2026-11-30.jsonl"


def series(symbol: str, bar: str):
    if bar == "1h":
        return pm.read_ohlcv(pm.INTRA / f"{symbol}_1h.csv")
    for d in (pm.STOCK, pm.ETF, pm.PANEL):
        f = d / f"{symbol}_1d.csv"
        if f.exists():
            return pm.read_ohlcv(f)
    return None


def resolve(rows: list[dict]) -> list[dict]:
    changed = False
    for r in rows:
        if r.get("resolved") or not r.get("logged_utc"):
            continue
        df = series(r["symbol"], r["bar"])
        if df is None:
            continue
        try:
            pos = df.index.get_indexer([r["last_bar_utc"]])[0]
        except Exception:
            continue
        if pos < 0:
            continue
        target = pos + r["horizon_bars"]
        if target >= len(df):
            continue
        entry = float(df["close"].iloc[pos])
        exitp = float(df["close"].iloc[target])
        ret = exitp / entry - 1.0
        r["resolved"] = True
        r["resolution"] = {
            "resolved_utc": datetime.now(timezone.utc).isoformat(),
            "exit_bar_utc": str(df.index[target]),
            "entry_close": entry, "exit_close": exitp,
            "return": round(ret, 6),
            "hit": bool((ret > 0) == (r["direction"] == "UP")),
            "up": bool(ret > 0),
        }
        changed = True
    return changed and rows or rows


def report(rows: list[dict]) -> None:
    done = [r for r in rows if r.get("resolved")]
    pending = [r for r in rows if not r.get("resolved")]
    print(f"forecasts: {len(rows)} | resolved: {len(done)} | pending: {len(pending)}")
    if not done:
        return
    hits = np.array([r["resolution"]["hit"] for r in done], float)
    ups = np.array([r["resolution"]["up"] for r in done], float)
    print(f"hit rate: {hits.mean():.3f} (n={len(hits)}) | up-rate: {ups.mean():.3f} "
          f"| base rate quoted: {np.mean([r['base_rate'] for r in done]):.3f}")
    brier = np.mean([(r["p_up_calibrated"] - r["resolution"]["up"]) ** 2 for r in done])
    brier_base = np.mean([(r["base_rate"] - r["resolution"]["up"]) ** 2 for r in done])
    print(f"Brier: model {brier:.4f} vs base-rate {brier_base:.4f} "
          f"({'model better' if brier < brier_base else 'base rate better — no edge shown'})")
    print("\ncalibration (quoted probability vs realised up-rate)")
    bins = [(0.0, 0.4), (0.4, 0.47), (0.47, 0.53), (0.53, 0.6), (0.6, 1.0)]
    for lo, hi in bins:
        sel = [r for r in done if lo <= r["p_up_calibrated"] < hi]
        if sel:
            print(f"  p in [{lo:.2f},{hi:.2f}): n={len(sel):2d} "
                  f"realised up {np.mean([r['resolution']['up'] for r in sel]):.3f} "
                  f"mean quoted {np.mean([r['p_up_calibrated'] for r in sel]):.3f}")
    for r in done:
        res = r["resolution"]
        print(f"  {r['symbol']:9s} {r['bar']:2s} h{r['horizon_bars']} "
              f"{r['direction']:4s} p={r['p_up_calibrated']:.3f} "
              f"ret={res['return']:+.4%} {'HIT' if res['hit'] else 'miss'}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", type=int, default=0, help="re-check every N seconds")
    a = ap.parse_args()
    while True:
        if not LEDGER.exists():
            print(f"no ledger at {LEDGER}")
            return 1
        rows = [json.loads(l) for l in LEDGER.read_text(encoding="utf-8").splitlines() if l.strip()]
        resolve(rows)
        LEDGER.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        report(rows)
        if not a.watch:
            return 0
        time.sleep(a.watch)


if __name__ == "__main__":
    sys.exit(main())
