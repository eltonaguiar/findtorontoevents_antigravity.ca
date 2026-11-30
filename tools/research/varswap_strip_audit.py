#!/usr/bin/env python3
"""Audit the variance-swap replication cost on 168 real SPX chains.

`tools/research/var_swap_forward.py` sells VIX^2 and pays realised variance, charging a dealer
bid-ask of 0.75 vol points on the strike. That number was an assumption resting on a single chain.
This file measures the same thing on every real chain available: what does it actually cost to
replicate a 30-day variance swap with a static 1/K^2 option strip, and how close is the replica's
implied variance to quoted VIX^2?

Method (CBOE / Carr-Madan, r = 0, discrete strikes):
    sigma^2 = (2/T) * sum_i (dK_i / K_i^2) * Q(K_i)  -  (1/T) * (F/K0 - 1)^2
with Q the OUT-OF-THE-MONEY option (puts below K0, calls above), priced at mid / bid / ask
separately, so the difference between the ask- and bid-replicated variance IS the executable
round-trip cost of the replica.

Outputs
  research/VAR_SWAP_STRIP_AUDIT_2026-11-30.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "data" / "cache" / "spx_chain"
OUT = REPO / "research" / "VAR_SWAP_STRIP_AUDIT_2026-11-30.json"
sys.path.insert(0, str(REPO / "tools" / "research"))
from vrp_forward import fetch  # noqa: E402

ASSUMED_SPREAD = 0.75          # vol points, the sealed assumption in the var-swap prereg


def strip_variance(d: pd.DataFrame, price: str) -> float | None:
    """CBOE-style model-free variance from one chain at `price` in {mid, bid, ask}."""
    f = float(d["f"].iloc[0])
    if not np.isfinite(f) or f <= 0:
        f = float(d["S"].iloc[0])
    T = max(float(d["dte"].iloc[0]), 1.0) / 365.0
    q = d.copy()
    q = q[(q.bid > 0) & (q.ask > 0) & (q.K > 0)]
    if len(q) < 20:
        return None
    if price == "mid":
        q["px"] = (q.bid + q.ask) / 2.0
    elif price == "bid":
        q["px"] = q.bid
    else:
        q["px"] = q.ask
    # out-of-the-money only: puts below the forward, calls above
    q = q[((q.option == "put") & (q.K < f)) | ((q.option == "call") & (q.K > f))]
    if len(q) < 15:
        return None
    q = q.sort_values("K")
    k = q.K.to_numpy(dtype=float)
    px = q.px.to_numpy(dtype=float)
    if len(k) < 5:
        return None
    dk = np.empty_like(k)
    dk[1:-1] = (k[2:] - k[:-2]) / 2.0
    dk[0] = k[1] - k[0]
    dk[-1] = k[-1] - k[-2]
    total = float(2.0 / T * (dk / k ** 2 * px).sum())
    k0 = float(k[np.argmin(np.abs(k - f))])
    corr = float((1.0 / T) * (f / k0 - 1.0) ** 2)
    return max(total - corr, 0.0)


def main() -> int:
    man = json.loads((CACHE / "manifest.json").read_text())
    vix_d = fetch("^VIX")
    if vix_d is None:
        print("FATAL: ^VIX unavailable")
        return 2
    import pyarrow.parquet as pq

    rows = []
    for day in sorted(man):
        fp = CACHE / "raw" / f"{day}.parquet"
        if not fp.exists():
            continue
        d = pq.read_table(fp).to_pandas()
        if len(d) < 40:
            continue
        ts = pd.Timestamp(day)
        v = float(vix_d.asof(ts))
        vm, vb, va = (strip_variance(d, p) for p in ("mid", "bid", "ask"))
        if vm is None or vb is None or va is None:
            continue
        f = float(d["f"].iloc[0])
        q = d[(d.bid > 0) & (d.ask > 0)]
        rows.append({
            "date": day, "vix": round(v, 2),
            "strip_mid_vol_pts": round(math.sqrt(vm) * 100, 3),
            "strip_bid_vol_pts": round(math.sqrt(vb) * 100, 3),
            "strip_ask_vol_pts": round(math.sqrt(va) * 100, 3),
            "mid_minus_vix": round(math.sqrt(vm) * 100 - v, 3),
            "half_spread_vol_pts": round((math.sqrt(va) * 100 - math.sqrt(vb) * 100) / 2.0, 3),
            "lowest_strike_over_forward": round(float(q.K.min() / f), 3),
        })

    df = pd.DataFrame(rows)
    if not len(df):
        print("no usable chains")
        return 1

    half = df.half_spread_vol_pts
    summary = {
        "n_days": int(len(df)),
        "window": [df.date.min(), df.date.max()],
        "mid_minus_vix_vol_pts": {"mean": round(float(df.mid_minus_vix.mean()), 2),
                                  "median": round(float(df.mid_minus_vix.median()), 2),
                                  "sd": round(float(df.mid_minus_vix.std()), 2),
                                  "abs_mean": round(float(df.mid_minus_vix.abs().mean()), 2)},
        "replication_half_spread_vol_pts": {
            "mean": round(float(half.mean()), 3), "median": round(float(half.median()), 3),
            "p10": round(float(half.quantile(.10)), 3), "p90": round(float(half.quantile(.90)), 3)},
        "assumed_dealer_spread_vol_pts": ASSUMED_SPREAD,
        "replica_cost_as_pct_of_assumed": round(100 * float(half.median()) / ASSUMED_SPREAD, 1),
        "annual_roll_cost_vol_pts": round(12 * float(half.median()), 2),
        "note": "half_spread = (ask-replicated vol - bid-replicated vol)/2, i.e. what one round "
                "trip of the static strip costs. The OTC var swap charges a dealer spread on the "
                "strike instead; this bounds whether 0.75 vol pts is realistic.",
    }
    OUT.write_text(json.dumps({"summary": summary, "per_day": rows}, indent=1, default=float))

    print(json.dumps(summary, indent=1))
    print(f"\n{'date':12s} {'VIX':>6s} {'strip_mid':>10s} {'mid-VIX':>8s} {'half':>6s}")
    for r in rows[:: max(1, len(rows) // 8)]:
        print(f"{r['date']:12s} {r['vix']:6.2f} {r['strip_mid_vol_pts']:10.2f} "
              f"{r['mid_minus_vix']:+8.2f} {r['half_spread_vol_pts']:6.2f}")
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
