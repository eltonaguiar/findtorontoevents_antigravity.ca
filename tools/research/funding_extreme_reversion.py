#!/usr/bin/env python3
"""H: funding-rate extremes + high realised vol -> 8h reversion (LLM-sourced hypothesis).

Mechanism (as proposed): extreme perp funding marks a crowded side; when realised vol is
also in its top decile, clustered liquidations push price past fair value and it reverts by
the next settlement.

Signal, strictly causal:
  - funding percentile over the trailing 500 settlements (500 x 8h ~ 166 days)
  - extreme = above the 99.5th or below the 0.5th percentile of that trailing window
  - vol filter: 20-day realised vol of hourly log returns in its top decile of trailing 500
  - direction: extreme POSITIVE funding -> short (crowded longs); extreme NEGATIVE -> long
  - entry: close of the first 1h bar at/after the funding timestamp; exit: +8 bars (8h)
Reported gross and net (10 bp spot round trip), IS/OOS split, per-symbol and pooled.

Falsification (pre-committed): pooled gross <= 0, or |t| < 2 in both halves.

Run: /usr/bin/python3 tools/research/funding_extreme_reversion.py
Writes research/FUNDING_EXTREME_REVERSION_2026-11-30.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
FUND = REPO_ROOT / "data/cache/funding"
INTRA = REPO_ROOT / "data/cache/intraday"
OUT = REPO_ROOT / "research"

LOOKBACK = 500
HI_Q, LO_Q = 0.995, 0.005
VOL_Q = 0.90
HOLD_BARS = 8
COST = 0.0010          # 10 bp per trade (spot round trip)


def stats(x: np.ndarray) -> dict:
    x = np.asarray([v for v in x if np.isfinite(v)], float)
    if len(x) < 10:
        return {"n": int(len(x)), "mean_bp": None, "t": None}
    sd = x.std(ddof=1)
    return {"n": int(len(x)), "mean_bp": round(float(x.mean()) * 1e4, 2),
            "t": round(float(x.mean() / (sd / np.sqrt(len(x)))), 3) if sd > 0 else None,
            "hit": round(float((x > 0).mean()), 3)}


def one_symbol(sym: str) -> list[dict]:
    fp = FUND / f"{sym}_funding.csv"
    hp = INTRA / f"{sym}_1h.csv"
    if not fp.exists() or not hp.exists():
        return []
    f = pd.read_csv(fp)
    if "fundingRate" not in f.columns:
        return []
    tcol = "timestamp" if "timestamp" in f.columns else ("calc_time" if "calc_time" in f.columns else None)
    if tcol is None:
        return []
    f["ts"] = pd.to_datetime(f[tcol], utc=True, errors="coerce", unit="ms" if "timestamp" in f else None)
    f = f.dropna(subset=["ts"]).sort_values("ts")
    f["pct"] = f["fundingRate"].rolling(LOOKBACK).apply(
        lambda w: float((w <= w[-1]).mean()), raw=True)

    h = pd.read_csv(hp, usecols=["Date", "Close"])
    h["Date"] = pd.to_datetime(h["Date"], utc=True, errors="coerce")
    h = (h.dropna().drop_duplicates("Date").set_index("Date")["Close"].sort_index().astype(float))
    r = np.log(h).diff()
    rv = r.rolling(24 * 20).std()
    rv_pct = rv.rolling(LOOKBACK).apply(lambda w: float((w <= w[-1]).mean()), raw=True)

    out = []
    for _, row in f.dropna(subset=["pct"]).iterrows():
        p = row["pct"]
        if not (p >= HI_Q or p <= LO_Q):
            continue
        pos = h.index.searchsorted(row["ts"])
        if pos < 1 or pos >= len(h) - HOLD_BARS:
            continue
        entry_ts = h.index[pos]
        vp = rv_pct.get(entry_ts, np.nan)
        if not np.isfinite(vp) or vp < VOL_Q:
            continue
        entry, exit_ = h.iloc[pos], h.iloc[pos + HOLD_BARS]
        if entry <= 0 or exit_ <= 0:
            continue
        direction = -1.0 if p >= HI_Q else 1.0
        gross = direction * (exit_ / entry - 1.0)
        out.append({"symbol": sym, "ts": entry_ts, "funding": float(row["fundingRate"]),
                    "pct": float(p), "direction": direction,
                    "gross": float(gross), "net": float(gross - COST)})
    return out


def main() -> int:
    rows = []
    for fp in sorted(FUND.glob("*_funding.csv")):
        sym = fp.stem.replace("_funding", "")
        got = one_symbol(sym)
        if got:
            print(f"  {sym:10s} trades {len(got)}", file=sys.stderr)
        rows.extend(got)
    if not rows:
        print("no trades", file=sys.stderr)
        return 1
    d = pd.DataFrame(rows).sort_values("ts")
    cut = int(len(d) * 0.6)
    payload = {
        "task": "FUNDING_EXTREME_REVERSION",
        "hypothesis": "LLM-proposed (openrouter/free): funding extreme + top-decile vol -> "
                      "liquidation-cascade reversion by next settlement",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "design": {"lookback_settlements": LOOKBACK, "extreme_q": [LO_Q, HI_Q],
                   "vol_filter_q": VOL_Q, "hold_bars": HOLD_BARS, "cost_bps": COST * 1e4,
                   "symbols_with_funding": int(d["symbol"].nunique())},
        "gross_all": stats(d["gross"].to_numpy()),
        "net_all": stats(d["net"].to_numpy()),
        "gross_is": stats(d["gross"].iloc[:cut - 1].to_numpy()),
        "gross_oos": stats(d["gross"].iloc[cut:].to_numpy()),
        "net_oos": stats(d["net"].iloc[cut:].to_numpy()),
        "per_symbol": {s: stats(g["gross"].to_numpy()) for s, g in d.groupby("symbol")},
        "falsified_if": "pooled gross <= 0 or |t| < 2 in both halves",
    }
    (OUT / "FUNDING_EXTREME_REVERSION_2026-11-30.json").write_text(
        json.dumps(payload, indent=2, default=str))
    print(json.dumps({k: v for k, v in payload.items() if k != "per_symbol"}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
