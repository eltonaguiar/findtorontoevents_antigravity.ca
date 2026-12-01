#!/usr/bin/env python3
"""A real forward test on markets that are open right now: seal the prediction, then resolve it.

WHY THIS IS DIFFERENT FROM EVERYTHING ELSE IN THIS FOLDER
---------------------------------------------------------
Every other number in the VRP work is a backtest: the "out of sample" window is 2020-2026, which had
already happened when the code was written. This file is the opposite. It writes the prediction to disk
with a timestamp and a hash, and only then does the outcome come into existence. Nothing here can be
tuned after the fact, because the seal record is on disk and the resolver reads only that record.

WHAT IT PREDICTS
  sign(next H-minute return) for ~17 instruments across crypto, FX and futures - the three that are
  open at 03:38 UTC on a Monday night. Two predictors are sealed for every instrument, so the sample
  carries its own control:

    momentum   sign of the trailing 5-minute return
    coinflip   a deterministic pseudo-random sign derived from sha256(symbol + seal timestamp)

  The coinflip arm is not decoration. If momentum's hit rate is indistinguishable from it, the honest
  conclusion is that this horizon carries no directional signal - which is what all the daily work
  already found (directional AUC 0.51-0.52 everywhere).

HONEST LIMITS, STATED BEFORE THE RESULT
  - One seal is ONE period. Three rounds is three periods. This cannot establish an edge; it can only
    fail to find one, or produce a number that a later sample must confirm.
  - Instruments within a round are correlated (crypto moves together), so N observations do not mean N
    independent draws. The binomial p is reported with that caveat, not instead of it.
  - Yahoo intraday bars can lag. Instruments whose last bar is more than 15 minutes old at seal time are
    skipped rather than priced off a stale quote.
  - A hit rate near 50% here is the expected result and is not a failure of the test.

Usage
  python3 tools/research/quick_forward_test.py --seal --horizon-min 4
  python3 tools/research/quick_forward_test.py --resolve <id>
  python3 tools/research/quick_forward_test.py --status
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
LEDGER = REPO / "research" / "quick_forward_ledger.jsonl"
MAX_BAR_AGE_MIN = 15

BASKET = {
    "BTC-USD": "crypto", "ETH-USD": "crypto", "SOL-USD": "crypto", "DOGE-USD": "crypto",
    "XRP-USD": "crypto", "ADA-USD": "crypto", "AVAX-USD": "crypto", "LINK-USD": "crypto",
    "EURUSD=X": "forex", "GBPUSD=X": "forex", "USDJPY=X": "forex", "AUDUSD=X": "forex",
    "USDCAD=X": "forex",
    "ES=F": "futures", "NQ=F": "futures", "CL=F": "futures", "GC=F": "futures",
}


def _bars(symbol: str) -> pd.Series | None:
    import yfinance as yf
    try:
        d = yf.download(symbol, period="1d", interval="1m", progress=False, auto_adjust=False)
    except Exception as e:
        print(f"  ! {symbol}: {type(e).__name__}: {str(e)[:60]}")
        return None
    if d is None or len(d) == 0:
        return None
    c = d["Close"]
    if hasattr(c, "columns"):
        c = c.iloc[:, 0]
    c = c.dropna()
    if len(c) < 25:
        return None
    c.index = pd.to_datetime(c.index, utc=True)
    return c.sort_index()


def _records() -> list[dict]:
    if not LEDGER.exists():
        return []
    return [json.loads(x) for x in LEDGER.read_text().splitlines() if x.strip()]


def _append(rec: dict) -> None:
    with LEDGER.open("a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def seal(horizon_min: int) -> int:
    now = datetime.now(timezone.utc)
    rows, skipped = [], []
    for sym, cls in BASKET.items():
        c = _bars(sym)
        if c is None:
            skipped.append({"symbol": sym, "why": "no usable 1m bars"})
            continue
        bar_age = (now - c.index[-1].to_pydatetime()).total_seconds() / 60.0
        if bar_age > MAX_BAR_AGE_MIN:
            skipped.append({"symbol": sym, "why": f"last bar {bar_age:.0f} min old"})
            continue
        px = c.to_numpy(float)
        ret5 = float(px[-1] / px[-6] - 1.0)
        ret20 = float(px[-1] / px[-21] - 1.0)
        vol20 = float(np.std(np.diff(np.log(px[-21:])), ddof=1))
        pred = 1 if ret5 >= 0 else -1
        h = hashlib.sha256(f"{sym}|{now.isoformat()}".encode()).digest()
        coin = 1 if h[0] % 2 == 0 else -1
        rows.append({"symbol": sym, "asset_class": cls,
                     "seal_price": round(float(px[-1]), 6),
                     "last_bar_ts": c.index[-1].isoformat(),
                     "bar_age_min": round(bar_age, 1),
                     "ret_5m": round(ret5, 6), "ret_20m": round(ret20, 6),
                     "vol_20m": round(vol20, 6),
                     "pred_momentum": pred, "pred_coinflip": coin})
    if not rows:
        print("FATAL: nothing could be priced")
        return 2
    payload = {"kind": "seal", "seal_ts": now.isoformat(), "horizon_min": horizon_min,
               "instruments": rows}
    payload["sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode()).hexdigest()
    payload["id"] = f"QF-{now.strftime('%Y%m%dT%H%M%SZ')}"
    _append(payload)
    print(f"SEALED {payload['id']} at {payload['seal_ts']} horizon {horizon_min}m "
          f"({len(rows)} instruments, {len(skipped)} skipped)")
    print(f"  sha256 {payload['sha256'][:16]}…")
    for s in skipped:
        print(f"  skipped {s['symbol']}: {s['why']}")
    return 0


def resolve(seal_id: str) -> int:
    seals = [r for r in _records() if r.get("kind") == "seal" and r.get("id") == seal_id]
    if not seals:
        print(f"FATAL: no seal {seal_id}")
        return 2
    s = seals[0]
    t0 = datetime.fromisoformat(s["seal_ts"])
    t1 = t0 + timedelta(minutes=int(s["horizon_min"]))
    now = datetime.now(timezone.utc)
    if now < t1:
        print(f"not yet: {int((t1 - now).total_seconds())}s until the horizon closes")
        return 0
    out = []
    for ins in s["instruments"]:
        c = _bars(ins["symbol"])
        if c is None:
            continue
        win = c[(c.index > t0) & (c.index <= t1)]
        if len(win) == 0:
            out.append({"symbol": ins["symbol"], "resolved": False, "why": "no bars in window"})
            continue
        real = float(win.iloc[-1]) / float(ins["seal_price"]) - 1.0
        if abs(real) < 1e-12:
            out.append({"symbol": ins["symbol"], "resolved": False, "why": "zero return"})
            continue
        sign = 1 if real > 0 else -1
        out.append({"symbol": ins["symbol"], "asset_class": ins["asset_class"],
                    "resolved": True, "realised_ret": round(real, 6),
                    "hit_momentum": int(sign == ins["pred_momentum"]),
                    "hit_coinflip": int(sign == ins["pred_coinflip"])})
    res = [o for o in out if o.get("resolved")]
    summary = {"n": len(res)}
    if res:
        hm = float(np.mean([o["hit_momentum"] for o in res]))
        hc = float(np.mean([o["hit_coinflip"] for o in res]))
        summary.update({"hit_rate_momentum": round(hm, 4), "hit_rate_coinflip": round(hc, 4)})
        for cls in ("crypto", "forex", "futures"):
            sub = [o for o in res if o["asset_class"] == cls]
            if sub:
                summary[f"hit_rate_momentum_{cls}"] = round(
                    float(np.mean([o["hit_momentum"] for o in sub])), 4)
                summary[f"n_{cls}"] = len(sub)
        try:
            from scipy.stats import binomtest
            summary["binom_p_momentum_vs_50"] = round(
                float(binomtest(sum(o["hit_momentum"] for o in res), len(res), 0.5).pvalue), 4)
        except Exception:
            pass
    rec = {"kind": "resolve", "id": seal_id, "resolved_at": now.isoformat(),
           "horizon_min": s["horizon_min"], "results": out, "summary": summary}
    _append(rec)
    print(json.dumps(summary, indent=1))
    return 0


def status() -> int:
    recs = _records()
    seals = {r["id"]: r for r in recs if r.get("kind") == "seal"}
    done = {r["id"] for r in recs if r.get("kind") == "resolve"}
    print(f"seals {len(seals)}  resolved {len(done)}  open {len(set(seals) - done)}")
    for i, s in seals.items():
        print(f"  {i} {s['seal_ts']} {s['horizon_min']}m n={len(s['instruments'])} "
              f"{'RESOLVED' if i in done else 'open'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seal", action="store_true")
    ap.add_argument("--resolve", default=None)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--horizon-min", type=int, default=4)
    a = ap.parse_args()
    if a.seal:
        return seal(a.horizon_min)
    if a.resolve:
        return resolve(a.resolve)
    return status()


if __name__ == "__main__":
    raise SystemExit(main())
