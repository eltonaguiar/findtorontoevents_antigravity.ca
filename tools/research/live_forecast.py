#!/usr/bin/env python3
"""Live next-bar forecast with an honest, calibrated probability.

Same pipeline as tools/research/predictability_matrix.py (same features, same model,
same walk-forward folds), so the probability quoted live is the one the backtest
measured — not a second, prettier model.

The output deliberately separates two numbers that are usually conflated:
  p_up_calibrated : the model's probability, isotonic-calibrated on its own OOS folds
  hit_rate_ci     : what the OOS folds actually delivered, with a bootstrap CI
If the second interval contains the base rate, the first number is not an edge.

Run: /usr/bin/python3 tools/research/live_forecast.py --symbol AAPL --bar 1d --horizon 1
     /usr/bin/python3 tools/research/live_forecast.py --symbol BTCUSDT --bar 1h --horizon 4
Appends research/live_forecasts_2026-11-30.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools/research"))
import predictability_matrix as pm  # noqa: E402

LEDGER = REPO_ROOT / "research/live_forecasts_2026-11-30.jsonl"
BLOCKS = [(0.55, 0.70), (0.70, 0.85), (0.85, 1.00)]


def locate(symbol: str, bar: str) -> tuple[Path, str]:
    if bar == "1h":
        f = pm.INTRA / f"{symbol}_1h.csv"
        if not f.exists():
            raise SystemExit(f"no hourly cache for {symbol}")
        return f, pm.classify(f.name, "intraday")
    for kind, d in (("stock", pm.STOCK), ("etf", pm.ETF), ("panel", pm.PANEL)):
        f = d / f"{symbol}_1d.csv"
        if f.exists():
            return f, kind
    raise SystemExit(f"no cached series for {symbol} at {bar}")


def model() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=60, max_depth=3, learning_rate=0.08,
        min_samples_leaf=40, random_state=pm.SEED)


def build(df: pd.DataFrame, h: int):
    X = pm.features(df)
    fwd = np.log(df["close"].shift(-h) / df["close"])
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan
    d = X.copy()
    d["y"] = y
    lab = d.dropna()
    latest_X = X.iloc[[-1]].fillna(0.0)      # feature row for the next, unresolved bar
    return lab, latest_X


def walk_forward(lab: pd.DataFrame, h: int):
    n = len(lab)
    Xv = lab.drop(columns=["y"]).to_numpy(float)
    yv = lab["y"].to_numpy(float)
    P, T, folds = [], [], []
    for lo, hi in BLOCKS:
        te0, te1 = int(n * lo), int(n * hi)
        tr_end = te0 - h
        if tr_end < 200 or te1 - te0 < 60:
            continue
        Xtr, ytr = Xv[max(0, tr_end - pm.MAX_TRAIN):tr_end], yv[max(0, tr_end - pm.MAX_TRAIN):tr_end]
        Xte, yte = Xv[te0:te1], yv[te0:te1]
        if len(np.unique(ytr)) < 2 or len(np.unique(yte)) < 2:
            continue
        m = model().fit(Xtr, ytr)
        p = m.predict_proba(Xte)[:, 1]
        P.append(p)
        T.append(yte)
        folds.append({"auc": round(float(roc_auc_score(yte, p)), 4),
                      "n": int(len(yte)), "base": round(float(yte.mean()), 4)})
    if not P:
        return None
    return np.concatenate(P), np.concatenate(T), folds


def boot_hit_ci(correct: np.ndarray, n_boot: int = 2000, seed: int = 7):
    rng = np.random.default_rng(seed)
    n = len(correct)
    means = [rng.choice(correct, n, replace=True).mean() for _ in range(n_boot)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--bar", default="1d", choices=["1d", "1h"])
    ap.add_argument("--horizon", type=int, default=1)
    ap.add_argument("--no-log", action="store_true")
    a = ap.parse_args()

    path, kind = locate(a.symbol, a.bar)
    df = pm.read_ohlcv(path)
    if df is None:
        raise SystemExit("series too short / unreadable")
    if a.bar == "1h" and a.horizon == 4:
        df = pm.resample_4h(df)
    lab, latest_X = build(df, a.horizon)
    if len(lab) < 500:
        raise SystemExit(f"only {len(lab)} labelled rows — refusing to quote a probability")

    wf = walk_forward(lab, a.horizon)
    if wf is None:
        raise SystemExit("walk-forward produced no folds")
    P, T, folds = wf
    auc = float(roc_auc_score(T, P))
    base = float(T.mean())
    acc = float(((P > 0.5) == (T > 0.5)).mean())
    hit_lo, hit_hi = boot_hit_ci(((P > 0.5) == (T > 0.5)).astype(float))

    # isotonic calibration fitted on the model's own OOS predictions
    iso = IsotonicRegression(out_of_bounds="clip").fit(P, T)

    final = model().fit(lab.drop(columns=["y"]).to_numpy(float),
                        lab["y"].to_numpy(float))
    p_raw = float(final.predict_proba(latest_X.to_numpy(float))[0, 1])
    p_cal = float(iso.predict([p_raw])[0])

    row = {
        "id": str(uuid.uuid4())[:8],
        "logged_utc": datetime.now(timezone.utc).isoformat(),
        "symbol": a.symbol, "asset_class": kind.upper() or "UNKNOWN", "bar": a.bar,
        "horizon_bars": a.horizon,
        "last_bar_utc": str(df.index[-1]), "last_close": float(df["close"].iloc[-1]),
        "p_up_raw": round(p_raw, 4), "p_up_calibrated": round(p_cal, 4),
        "direction": "UP" if p_cal >= 0.5 else "DOWN",
        "oos_auc": round(auc, 4), "oos_acc": round(acc, 4),
        "oos_hit_rate_ci95": [round(hit_lo, 4), round(hit_hi, 4)],
        "base_rate": round(base, 4),
        "folds": folds,
        "n_labelled": int(len(lab)), "calibration": "isotonic on pooled OOS probs",
        "gate_note": (
            "candidate edge, forward-test only"
            if (not (hit_lo <= base <= hit_hi)) and (auc - 0.5) >= 0.05
            else f"not a demonstrated edge (AUC lift {auc - 0.5:+.3f} vs 0.50; hit CI "
                 f"[{hit_lo:.3f},{hit_hi:.3f}] vs base {base:.3f})"),
        "certainty_band_95": [round(hit_lo, 4), round(hit_hi, 4)],
        "model": "HistGradientBoostingClassifier(max_iter=60,max_depth=3)",
        "features_src": "tools/research/predictability_matrix.py",
    }
    if not a.no_log:
        with LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    print(f"{a.symbol} {a.bar} h={a.horizon}: P(up)={p_cal:.3f} (raw {p_raw:.3f}) "
          f"| OOS AUC {auc:.3f} vs base {base:.3f} | hit {acc:.3f} "
          f"CI [{hit_lo:.3f},{hit_hi:.3f}]")
    print(f"  last bar {df.index[-1]} close {row['last_close']:.4f} -> {row['direction']} "
          f"| logged {row['id']} | {row['gate_note']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
