#!/usr/bin/env python3
"""IT-24 — does the cascade effect survive when the event is conditioned on PREDICTED volatility?

Registered in research/prereg_it23_30_2026-11-30.md.

Vol model (causal): HAR-style OLS of next-hour |r| on [rv_1h, rv_1d, rv_1w, const], fitted on an
expanding window that ends 12 bars before the prediction bar, refit every 30 calendar days.
Conditioning threshold: expanding 75th percentile of past predictions, shifted one bar.

The point: the forced-flow cell passed at trade level and failed at day level because its P&L came
from a handful of days. If those days were high-predicted-vol days, the conditioning is the fix.
If not, the cell is dead and this test says so.

Writes research/VOL_CONDITIONED_CASCADE_2026-11-30.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from daylevel import run as day_run                      # noqa: E402
from forced_flow_orderflow import annotate, build_panel  # noqa: E402

SYMS = "BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT,XRPUSDT,DOGEUSDT".split(",")
REFIT_BARS = 12 * 24 * 30     # 30 days of 5-min bars
PURGE = 12
MIN_TRAIN = 12 * 24 * 45


def har_pred(df: pd.DataFrame) -> pd.Series:
    r = np.log(df["close"]).diff()
    rv1h = np.sqrt((r ** 2).rolling(12).sum())
    rv1d = np.sqrt((r ** 2).rolling(288).sum())
    rv1w = np.sqrt((r ** 2).rolling(2016).sum())
    y = np.abs(df["fwd_1h"])
    X = np.column_stack([rv1h, rv1d, rv1w, np.ones(len(df))])
    ok = np.isfinite(X).all(axis=1) & np.isfinite(y)
    pred = np.full(len(df), np.nan)
    i = MIN_TRAIN
    while i < len(df):
        cut = max(0, i - PURGE)
        tr = ok[:cut]
        if tr.sum() > 1000:
            try:
                beta, *_ = np.linalg.lstsq(X[:cut][tr], y[:cut][tr], rcond=None)
            except np.linalg.LinAlgError:
                beta = None
            if beta is not None:
                end = min(len(df), i + REFIT_BARS)
                block = X[i:end]
                good = ok[i:end]
                pred[i:end] = np.where(good, block @ beta, np.nan)
        i += REFIT_BARS
    return pd.Series(pred, index=df.index)


def main() -> int:
    results, pooled = {}, {}
    panels = {s: annotate(build_panel(s)) for s in SYMS}
    for sym, df in panels.items():
        df = df.assign(pred_vol=har_pred(df))
        df["vol_q75"] = df["pred_vol"].expanding(min_periods=12 * 24 * 30).quantile(0.75).shift(1)
        hi = df["pred_vol"] > df["vol_q75"]
        for sig in ("sell_cascade", "buy_cascade"):
            for cond, mask in (("high_vol", df[sig] & hi), ("low_vol", df[sig] & ~hi)):
                r = day_run(df, mask.fillna(False), h="1h", h_bars=12,
                            label=f"{sym}|{sig}|{cond}")
                results[f"{sym}|{sig}|{cond}"] = r
                for period in ("IS", "OOS"):
                    if period in r:
                        cell = r[period]
                        pooled.setdefault(f"{sig}|{cond}|{period}", []).append(
                            {"n_days": cell.get("n_days", 0),
                             "mean_effect_bp": cell.get("mean_effect_bp", float("nan")),
                             "t": cell.get("t", float("nan")),
                             "hit_rate": cell.get("hit_rate", float("nan"))})
    summary = {}
    for key, rows in pooled.items():
        eff = [x["mean_effect_bp"] for x in rows if x["n_days"] >= 5]
        summary[key] = {"symbols": len(eff), "mean_effect_bp": float(np.mean(eff)) if eff else np.nan,
                        "per_symbol": rows}
        print(f"{key:34s} symbols={len(eff)} mean={np.mean(eff) if eff else float('nan'):+7.2f} bp")
    # verdicts use the per-symbol day-level results, requiring agreement across symbols
    verdicts = {}
    for sig in ("sell_cascade", "buy_cascade"):
        cells = [v for k, v in results.items() if f"|{sig}|high_vol" in k and "OOS" in v]
        pos = [c for c in cells if c["OOS"].get("t", 0) >= 2 and c["OOS"].get("mean_effect_bp", 0) > 0]
        verdicts[f"{sig}|high_vol"] = {
            "symbols_with_oos_t_ge_2": len(pos), "symbols_tested": len(cells),
            "verdict": "PASS_DAYLEVEL" if len(pos) >= 4 else "REFUTED"}
    payload = {"prereg": "research/prereg_it23_30_2026-11-30.md",
               "note": "pred_vol from expanding HAR OLS, refit every 30d, purge 12 bars",
               "pooled": summary, "verdicts": verdicts, "per_symbol_cells": results}
    with open("research/VOL_CONDITIONED_CASCADE_2026-11-30.json", "w") as fh:
        json.dump(payload, fh, indent=1)
    print("\n", json.dumps(verdicts, indent=1))
    print("wrote research/VOL_CONDITIONED_CASCADE_2026-11-30.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
