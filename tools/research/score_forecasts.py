#!/usr/bin/env python3
"""IT-29 — score the live forecast ledger against realised bars.

The ledger (`research/live_forecasts_2026-11-30.jsonl`) is the only forward evidence the
programme produces: each row is a calibrated probability logged *before* the bar closed.
This script resolves every row whose horizon has elapsed in the cached series, writes the
outcome back into a scored file, and reports Brier score and directional hit rate against the
base rate. Unresolved rows stay PENDING — they are not silently dropped.

Writes research/LIVE_FORECAST_SCORES_2026-11-30.json (does not mutate the ledger).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/research"))
import predictability_matrix as pm  # noqa: E402

LEDGER = REPO / "research/live_forecasts_2026-11-30.jsonl"
OUT = REPO / "research/LIVE_FORECAST_SCORES_2026-11-30.json"


def series(symbol: str, bar: str) -> pd.Series | None:
    if bar == "1h":
        f = pm.INTRA / f"{symbol}_1h.csv"
    else:
        f = None
        for d in (pm.STOCK, pm.ETF, pm.PANEL):
            cand = d / f"{symbol}_1d.csv"
            if cand.exists():
                f = cand
                break
    if f is None or not Path(f).exists():
        return None
    df = pm.read_ohlcv(Path(f))
    return None if df is None else df["close"]


def main() -> int:
    rows = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()]
    scored, pending = [], []
    for r in rows:
        s = series(r["symbol"], r["bar"])
        if s is None:
            pending.append({**r, "reason": "no cached series"})
            continue
        entry_ts = pd.Timestamp(r["last_bar_utc"])
        try:
            entry = s.loc[entry_ts]
        except KeyError:
            entry = s.iloc[s.index.get_indexer([entry_ts], method="ffill")[0]] if len(s) else None
            if entry is None:
                pending.append({**r, "reason": "entry bar not in series"})
                continue
        after = s[s.index > entry_ts]
        h = int(r["horizon_bars"])
        if len(after) < h:
            pending.append({**r, "reason": f"only {len(after)}/{h} bars after entry"})
            continue
        exit_px = float(after.iloc[h - 1])
        ret = float(np.log(exit_px / float(entry)))
        y = 1 if ret > 0 else 0
        pred_up = r["direction"] == "UP"
        hit = int((ret > 0) == pred_up)
        scored.append({**r, "resolved_exit_utc": str(after.index[h - 1]), "entry_px": float(entry),
                       "exit_px": exit_px, "realised_logret": ret, "y": y, "hit": hit,
                       "brier": (float(r["p_up_calibrated"]) - y) ** 2})
    out = {"as_of_utc": pd.Timestamp.utcnow().isoformat(), "n_rows": len(rows),
           "n_resolved": len(scored), "n_pending": len(pending), "scored": scored,
           "pending": [{k: p.get(k) for k in ("id", "symbol", "bar", "horizon_bars",
                                              "last_bar_utc", "direction", "reason")}
                       for p in pending]}
    if scored:
        y = np.array([s["y"] for s in scored])
        p = np.array([float(s["p_up_calibrated"]) for s in scored])
        base = y.mean()
        out["summary"] = {
            "hit_rate": float(np.mean([s["hit"] for s in scored])),
            "base_rate_up": float(base),
            "brier": float(np.mean((p - y) ** 2)),
            "brier_base_rate": float(np.mean((base - y) ** 2)),
            "mean_abs_confidence_error": float(np.mean(np.abs(p - y))),
            "n": len(scored),
        }
        print(f"resolved {len(scored)}/{len(rows)}: hit={out['summary']['hit_rate']:.3f} "
              f"base={base:.3f} Brier={out['summary']['brier']:.3f} "
              f"(base-rate Brier {out['summary']['brier_base_rate']:.3f})")
    else:
        out["summary"] = {"note": "nothing resolved yet"}
    print(f"pending {len(pending)}: " + ", ".join(
        f"{p['symbol']}/{p['bar']}h{p['horizon_bars']} ({p['reason']})" for p in pending))
    OUT.write_text(json.dumps(out, indent=1))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
