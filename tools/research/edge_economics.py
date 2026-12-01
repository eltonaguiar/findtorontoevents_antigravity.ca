#!/usr/bin/env python3
"""Can a matrix cell actually beat the market? — cost-aware economics test.

WHY THIS EXISTS
---------------
A gate pass in `predictability_matrix.py` says a cell's pooled AUC beat its own
shuffled-label null. That is a *statistical* result. It is not a tradable one, and
on 2026-12-01 the gap between the two turned out to be the whole story: the best
cell in the 578-cell matrix (USDCHF 1h/1h, AUC 0.5542, Bonferroni p ~ 5e-17) has
no tradable content at any holding period. The implied reversal grosses +0.256 bps
per bar against a 2.3 bps spread. Statistically real, economically dead.

CORRECTION (2026-12-01, later the same day). An earlier revision of this docstring
claimed the cell was "driven almost entirely by one feature -- the bar's high-low
range scores 0.5566 on its own". That was wrong, and `tools/research/fx_ablation.py`
retracted it. Measured properly the range is not the driver: range alone scores
0.5122 as a walk-forward model and 0.5229 as a univariate score, and removing
range from the full model costs 0.0020 AUC (0.5542 -> 0.5522). The leave-one-out
table instead names `hour` of day (session effect), worth 0.0284 AUC. A bare
session rule is statistically strong (t = 4.32 at 1h, t = 4.91 at 2h) but peaks
at ~1.01 bps gross per trade at a 4-hour hold -- still under the 2.3 bps round
trip. So the conclusion survives the correction: real signal, no retail edge.

So every cell that survives the statistics now has to survive this:

    net_bps_per_trade = mean( sign(p - 0.5) * forward_log_return ) - round_trip_cost

with the forward return measured on the *same* bars the AUC used, costs charged
per asset class, and a block bootstrap over the net series so the answer comes with
an interval instead of a point estimate.

What this deliberately does NOT do: optimise entry thresholds, size positions,
model slippage as a function of size, or compound. Those all make a bad number look
better. This is the cheapest honest question: does the raw directional call, held
for exactly one horizon, pay for its own friction?

Usage
    python3 tools/research/edge_economics.py \
        --matrix research/PREDICTABILITY_MATRIX_2026-12-01.json \
        --out research/EDGE_ECONOMICS_2026-12-01.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.research.predictability_matrix import (  # noqa: E402
    MAX_TRAIN, MIN_TEST, MIN_TRAIN, SEED, features, read_ohlcv, resample_4h)

# Round-trip cost in basis points. Deliberately the *optimistic* end of retail:
# if an edge cannot clear these, it cannot clear a worse venue either.
COST_BPS = {
    "CRYPTO": 16.0,   # taker in + taker out on a major venue, incl. slippage
    "FOREX": 2.3,     # ~1.2 pip round trip on a major pair
    "STOCKS": 5.0,    # commission-free but spread + slippage
    "ETF": 3.0,
    "BOND": 4.0,      # wider spreads in duration ETFs
    "FUTURES": 2.0,   # one tick each way on a liquid contract
    "OTHER": 10.0,
}
BARS_PER_YEAR = {"1h": 24 * 365, "1d": 365}

# Hourly FX and crypto are open continuously; equities/ETFs are ~252 sessions.
TRADING_BARS_PER_YEAR = {"1h": 24 * 252, "1d": 252}


CACHE_DIRS = ("intraday", "stock_long", "etf_long", "longpanel")


def _resolve_path(symbol: str, bar: str) -> Path | None:
    """Locate the series for a cell.

    The matrix JSON does not carry source paths (they are runner-local), so a cell
    has to be re-resolved from its (symbol, bar) pair against the same cache the
    matrix scanned. First hit wins; a symbol that exists in two caches is the same
    series, so the order does not matter here.
    """
    suffix = "_1h.csv" if bar == "1h" else "_1d.csv"
    for d in CACHE_DIRS:
        p = REPO_ROOT / "data/cache" / d / f"{symbol}{suffix}"
        if p.is_file():
            return p
    return None


def _ols_beta(y: np.ndarray, x: np.ndarray) -> float:
    """Market beta of the traded series against buy-and-hold. Reported because a
    long-biased rule in a rising sample is usually just beta wearing a costume."""
    if len(x) < 10 or np.std(x) == 0:
        return float("nan")
    return float(np.polyfit(x, y, 1)[0])


def evaluate(raw: dict, predictions_trades: int = 2000) -> dict | None:
    sym, cls, bar, h = raw["symbol"], raw["asset_class"], raw["bar"], int(raw["horizon_bars"])
    path = Path(raw["path"]) if raw.get("path") else _resolve_path(sym, bar)
    df = read_ohlcv(path) if path else None
    if df is None:
        print(f"  skip {sym} {bar} h={h}: series not found", file=sys.stderr)
        return None
    base = resample_4h(df) if (bar == "1h" and h == 4) else df

    X = features(base)
    fwd = np.log(base["close"].shift(-h) / base["close"])
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan
    data = X.copy()
    data["y"] = y
    data["fwd"] = fwd
    data = data.dropna()
    n = len(data)
    if n < MIN_TRAIN + MIN_TEST * 3:
        return None

    cols = [c for c in data.columns if c not in ("y", "fwd")]
    Xv = data[cols].to_numpy(float)
    yv = data["y"].to_numpy(float)
    fv = data["fwd"].to_numpy(float)

    blocks = [(0.55, 0.70), (0.70, 0.85), (0.85, 1.00)]
    rets, sides, bh_parts = [], [], []
    for lo, hi in blocks:
        te0, te1 = int(n * lo), int(n * hi)
        tr_end = te0 - h
        if tr_end < MIN_TRAIN or te1 - te0 < MIN_TEST:
            return None
        Xtr, ytr = Xv[max(0, tr_end - MAX_TRAIN):tr_end], yv[max(0, tr_end - MAX_TRAIN):tr_end]
        if len(np.unique(ytr)) < 2:
            return None
        m = HistGradientBoostingClassifier(max_iter=60, max_depth=3, learning_rate=0.08,
                                           min_samples_leaf=40, random_state=SEED)
        m.fit(Xtr, ytr)
        p = m.predict_proba(Xv[te0:te1])[:, 1]
        side = np.where(p > 0.5, 1.0, -1.0)
        rets.append(side * fv[te0:te1])
        sides.append(side)
        # Buy-and-hold must be measured on the SAME bars the strategy traded, not
        # on the full sample -- otherwise the beta comparison silently pairs
        # ~7.7k traded bars against 17k held ones.
        bh_parts.append(fv[te0:te1])

    gross = np.concatenate(rets)
    side = np.concatenate(sides)
    bh = np.concatenate(bh_parts)
    assert len(bh) == len(gross) == len(side), "trade and benchmark series misaligned"
    cost_bps = COST_BPS.get(cls, 10.0)
    net = gross - cost_bps / 1e4

    per_year = TRADING_BARS_PER_YEAR.get(bar, 252) / h
    # Block bootstrap: resample contiguous blocks so overlapping/autocorrelated
    # bars cannot manufacture a tight interval.
    rng = np.random.default_rng(SEED)
    blk = max(10, len(net) // 50)
    boot = []
    for _ in range(predictions_trades):
        start = rng.integers(0, max(1, len(net) - blk))
        chunk = net[start:start + blk]
        boot.append(chunk.mean())
    lo_ci, hi_ci = np.percentile(boot, [2.5, 97.5])

    return {
        "symbol": sym, "asset_class": cls, "bar": bar, "horizon_bars": h,
        "n_test": int(len(net)),
        "gross_bps_per_trade": round(float(gross.mean()) * 1e4, 3),
        "cost_bps_round_trip": cost_bps,
        "net_bps_per_trade": round(float(net.mean()) * 1e4, 3),
        "net_ci95_bps": [round(float(lo_ci) * 1e4, 3), round(float(hi_ci) * 1e4, 3)],
        "net_positive": bool(lo_ci > 0),
        "hit_rate_net": round(float((net > 0).mean()), 4),
        "long_fraction": round(float((side > 0).mean()), 4),
        "trades_per_year": round(float(per_year), 1),
        "total_net_return": round(float(net.sum()), 4),
        "buyhold_bps_per_bar": round(float(bh.mean()) * 1e4, 3),
        "beta_vs_buyhold": round(_ols_beta(net, bh), 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--matrix", default="research/PREDICTABILITY_MATRIX_2026-12-01.json")
    ap.add_argument("--out", default="research/EDGE_ECONOMICS_2026-12-01.json")
    ap.add_argument("--top", type=int, default=0,
                    help="evaluate the top N cells by AUC instead of only gate passers")
    args = ap.parse_args()

    m = json.load(open(args.matrix))
    cells = m["cells"]
    if args.top:
        chosen = sorted(cells, key=lambda c: -c["auc"])[:args.top]
    else:
        chosen = [c for c in cells if c.get("gate")]
    print(f"evaluating {len(chosen)} cells", file=sys.stderr)

    rows = []
    for c in chosen:
        r = evaluate(c)
        if r:
            rows.append(r)
    if not rows:
        print("no evaluable cells", file=sys.stderr)
        return 1
    df = pd.DataFrame(rows).sort_values("net_bps_per_trade", ascending=False)

    survivors = df[df["net_positive"]]
    payload = {
        "task": "EDGE_ECONOMICS",
        "matrix": args.matrix,
        "cost_model_bps": COST_BPS,
        "cost_note": "optimistic retail round-trip; net_bps_per_trade = mean(side*forward) - cost",
        "n_cells_evaluated": len(df),
        "n_net_positive_ci": int(len(survivors)),
        "verdict": ("SURVIVOR" if len(survivors) else
                    "NO_CELL_BEATS_COSTS — every statistically-passing cell loses money after friction"),
        "cells": df.to_dict(orient="records"),
    }
    Path(args.out).write_text(json.dumps(payload, indent=1))

    show = ["asset_class", "symbol", "bar", "horizon_bars", "n_test",
            "gross_bps_per_trade", "cost_bps_round_trip", "net_bps_per_trade",
            "net_ci95_bps", "hit_rate_net", "trades_per_year"]
    print(df[show].to_string(index=False))
    print(f"\nverdict: {payload['verdict']}")
    print(f"cells with a net-positive bootstrap CI: {len(survivors)} / {len(df)}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
