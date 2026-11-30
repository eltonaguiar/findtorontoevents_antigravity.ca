#!/usr/bin/env python3
"""
Honest next-bar direction model for stocks / crypto / forex.

Rules enforced here (no look-ahead):
  * every feature for bar t uses only bars <= t
  * the label for bar t is sign(close[t+1] - close[t])
  * walk-forward: the model that scores bar t is trained only on bars dated < t
  * reported metrics are always on out-of-sample bars

Run:  /usr/bin/python3 ml_direction_honest/walkforward.py [--quick]
Writes reports/ml_direction_walkforward_<UTC date>.json and prints a summary.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORTS = os.path.join(ROOT, "reports")

MIN_TRAIN = 500       # bars required before the first out-of-sample prediction
MAX_BARS = 3000       # analyse the most recent N bars per symbol (bounds runtime)
STEP = 63             # re-fit every 63 bars
HGB_MIN_TRAIN = 750   # gradient boosting needs more history


# ---------------------------------------------------------------- data loading
def load_csv(path: str, kind: str, symbol: str) -> pd.DataFrame | None:
    try:
        df = pd.read_csv(path)
    except Exception:
        return None
    df.columns = [c.strip() for c in df.columns]
    cols = {c.lower(): c for c in df.columns}
    date_col = next((cols[k] for k in ("date", "dt", "open_time", "timestamp") if k in cols), None)
    close_col = cols.get("close")
    if date_col is None or close_col is None:
        return None
    out = pd.DataFrame()
    ts = pd.to_datetime(df[date_col], errors="coerce", utc=True)
    out["date"] = ts.dt.tz_convert(None).dt.normalize()
    out["close"] = pd.to_numeric(df[close_col], errors="coerce")
    for c in ("open", "high", "low", "volume"):
        if c in cols:
            out[c] = pd.to_numeric(df[cols[c]], errors="coerce")
    out = out.dropna(subset=["date", "close"]).drop_duplicates("date").sort_values("date")
    if len(out) < MIN_TRAIN + 120:
        return None
    out["symbol"] = symbol
    out["asset_class"] = kind
    return out.reset_index(drop=True)


def load_universe() -> pd.DataFrame:
    frames = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data/cache/longpanel/*_1d.csv"))):
        sym = os.path.basename(path).replace("_1d.csv", "")
        kind = "crypto" if sym.endswith("-USD") else ("futures" if sym.endswith("_F") else "forex")
        f = load_csv(path, kind, sym)
        if f is not None:
            frames.append(f)
    for path in sorted(glob.glob(os.path.join(ROOT, "data/cache/stock_long/*_1d.csv"))):
        sym = os.path.basename(path).replace("_1d.csv", "")
        f = load_csv(path, "equity", sym)
        if f is not None:
            frames.append(f)
    for path in sorted(glob.glob(os.path.join(ROOT, "data/forex_rate_cache/*.csv"))):
        sym = os.path.basename(path).replace(".csv", "")
        f = load_csv(path, "forex", sym)
        if f is not None:
            frames.append(f)
    if not frames:
        raise SystemExit("no usable price files found")
    return pd.concat(frames, ignore_index=True)


# ------------------------------------------------------------------- features
def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / (dn + 1e-12))


def add_features(g: pd.DataFrame, horizon: int = 1) -> pd.DataFrame:
    """All columns here are known at the close of each row's date."""
    c = g["close"]
    r = c.pct_change()
    f = pd.DataFrame(index=g.index)
    for n in (1, 2, 5, 10, 20, 60):
        f[f"ret_{n}"] = c.pct_change(n)
    for n in (10, 20, 60):
        f[f"vol_{n}"] = r.rolling(n).std()
    for n in (5, 10, 20, 50, 100, 200):
        f[f"ma_dist_{n}"] = c / c.rolling(n).mean() - 1
    f["rsi_14"] = rsi(c, 14) / 100.0
    f["zscore_20"] = (c - c.rolling(20).mean()) / (c.rolling(20).std() + 1e-12)
    f["high_20_dist"] = c / c.rolling(20).max() - 1
    f["low_20_dist"] = c / c.rolling(20).min() - 1
    f["vol_ratio"] = f["vol_10"] / (f["vol_60"] + 1e-12)
    f["dow"] = g["date"].dt.dayofweek / 4.0
    f["month"] = (g["date"].dt.month - 1) / 11.0
    if "high" in g and "low" in g:
        f["hl_range"] = (g["high"] - g["low"]) / c
    if "volume" in g and g["volume"].notna().any():
        f["vol_z"] = (g["volume"] - g["volume"].rolling(20).mean()) / (
            g["volume"].rolling(20).std() + 1e-12
        )
    # labels: decision made at close t, outcome measured at close t+horizon
    f["target_ret"] = c.shift(-horizon) / c - 1.0
    f["target_dir"] = (f["target_ret"] > 0).astype(float)
    f.loc[f["target_ret"].isna(), "target_dir"] = np.nan
    return f


# ---------------------------------------------------------------- walk-forward
def walk_forward(g: pd.DataFrame, feat_cols: list[str], use_hgb: bool) -> pd.DataFrame:
    """Return out-of-sample rows with model probability + baselines attached."""
    rows = []
    methods = ["logit"] + (["hgb"] if use_hgb and len(g) >= HGB_MIN_TRAIN else [])
    start = MIN_TRAIN
    while start < len(g) - 1:
        stop = min(start + STEP, len(g))
        train = g.iloc[:start]
        test = g.iloc[start:stop]
        tr_mask = train["target_dir"].notna()
        if tr_mask.sum() < MIN_TRAIN * 0.8:
            start = stop
            continue
        X_tr = train.loc[tr_mask, feat_cols].to_numpy()
        y_tr = train.loc[tr_mask, "target_dir"].to_numpy().astype(int)
        X_te = test[feat_cols].to_numpy()
        ok = ~np.isnan(X_te).any(axis=1)
        if ok.sum() == 0:
            start = stop
            continue

        base_rate = float(y_tr.mean())
        out = test.loc[ok, ["date", "close", "target_ret", "target_dir"]].copy()
        out["base_rate"] = base_rate
        # baselines (no fitting needed)
        out["p_always_up"] = base_rate
        out["p_momentum"] = (test.loc[ok, "ret_1"] > 0).astype(float) * 0.75 + 0.125

        for m in methods:
            model = (
                make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
                if m == "logit"
                else HistGradientBoostingClassifier(
                    max_depth=3, max_iter=200, learning_rate=0.05, l2_regularization=1.0
                )
            )
            try:
                model.fit(X_tr, y_tr)
                out[f"p_{m}"] = model.predict_proba(X_te)[:, 1]
            except Exception:
                out[f"p_{m}"] = np.nan
        rows.append(out)
        start = stop
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def score(df: pd.DataFrame, col: str) -> dict:
    d = df.dropna(subset=[col, "target_ret", "target_dir"])
    if len(d) < 30:
        return {"n": int(len(d))}
    y = d["target_dir"].to_numpy().astype(int)
    p = np.clip(d[col].to_numpy(), 1e-6, 1 - 1e-6)
    pred = (p >= 0.5).astype(int)
    acc = float((pred == y).mean())
    try:
        auc = float(roc_auc_score(y, p))
    except Exception:
        auc = float("nan")
    brier = float(brier_score_loss(y, p))
    # economic check: long when p>0.5 else short
    side = np.where(p >= 0.5, 1.0, -1.0)
    pnl = side * d["target_ret"].to_numpy()
    se = pnl.std(ddof=1) / np.sqrt(len(pnl)) if len(pnl) > 2 else np.nan

    # Cost-aware variant. A 26bp round trip == 13bp per unit of |position|
    # change, so a +1 -> -1 flip costs 26bp. Without this the headline number
    # is gross and meaningless for a daily-flipping strategy.
    side_prev = np.concatenate([[0.0], side[:-1]])
    turnover = np.abs(side - side_prev)
    pnl_net = pnl - turnover * 13.0 / 1e4
    se_net = pnl_net.std(ddof=1) / np.sqrt(len(pnl_net)) if len(pnl_net) > 2 else np.nan

    # Compounding MUST be done per instrument. This frame pools 186 symbols; a
    # single cumulative product over pooled rows is not an account (it produced
    # +450,728,162% before this guard).
    total_net = None
    if "symbol" in d.columns:
        net_s = pd.Series(pnl_net, index=d.index)
        per = net_s.groupby(d["symbol"].values).apply(lambda s: float(np.prod(1.0 + s) - 1.0))
        total_net = {
            "mean_per_symbol": round(float(per.mean()), 4),
            "median_per_symbol": round(float(per.median()), 4),
            "frac_symbols_positive": round(float((per > 0).mean()), 4),
        }
    return {
        "n": int(len(d)),
        "accuracy": round(acc, 4),
        "auc": round(auc, 4) if auc == auc else None,
        "brier": round(brier, 4),
        "mean_daily_pnl_bp": round(float(pnl.mean()) * 1e4, 2),
        "pnl_t_stat": round(float(pnl.mean() / se), 2) if se and se > 0 else None,
        "mean_daily_pnl_bp_net_26bp": round(float(pnl_net.mean()) * 1e4, 2),
        "pnl_t_stat_net": round(float(pnl_net.mean() / se_net), 2) if se_net and se_net > 0 else None,
        "turnover_per_day": round(float(turnover.mean()), 3),
        "total_ret_net_per_symbol": total_net,
        "hit_rate_up_when_pred_up": round(float(y[pred == 1].mean()), 4) if (pred == 1).any() else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="skip gradient boosting")
    args = ap.parse_args()

    panel = load_universe()
    universe = sorted(panel["symbol"].unique())
    print(f"loaded {len(universe)} symbols, {len(panel):,} bars "
          f"({panel['asset_class'].value_counts().to_dict()})", flush=True)

    feat_cols: list[str] | None = None
    oos_parts, latest = [], []
    for i, (sym, g) in enumerate(panel.groupby("symbol"), 1):
        g = g.sort_values("date").reset_index(drop=True)
        if len(g) < MIN_TRAIN + 60:
            continue
        f = add_features(g)
        data = pd.concat([g[["date", "close", "asset_class"]], f], axis=1)
        # keep only feature columns that actually exist for this asset (forex has no OHLC/volume)
        cols = [c for c in f.columns if not c.startswith("target") and data[c].notna().any()]
        feat_cols = cols
        # drop warm-up rows only; the last row keeps its NaN target so it can be scored live
        data = data.dropna(subset=cols).tail(MAX_BARS).reset_index(drop=True)
        oos = walk_forward(data, cols, use_hgb=not args.quick)
        if oos.empty:
            continue
        oos["symbol"] = sym
        oos["asset_class"] = g["asset_class"].iloc[0]
        oos_parts.append(oos)

        # live guess: train on everything we have, predict the next (unknown) bar
        last_row = data.iloc[-1]
        if np.isnan(last_row[cols].to_numpy().astype(float)).any():
            continue
        tr = data[data["target_dir"].notna()]
        if len(tr) < MIN_TRAIN:
            continue
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
        model.fit(tr[cols].to_numpy(), tr["target_dir"].astype(int).to_numpy())
        p_up = float(model.predict_proba(last_row[cols].to_numpy().reshape(1, -1))[0, 1])
        latest.append({
            "symbol": sym,
            "asset_class": last_row["asset_class"],
            "as_of": str(pd.Timestamp(last_row["date"]).date()),
            "close": round(float(last_row["close"]), 6),
            "p_up_next_bar": round(p_up, 4),
            "signal": "long" if p_up > 0.55 else ("short" if p_up < 0.45 else "flat"),
            "train_bars": int(len(tr)),
        })
        if i % 10 == 0:
            print(f"  {i}/{len(universe)} symbols...", flush=True)

    oos_all = pd.concat(oos_parts, ignore_index=True)
    print(f"\nout-of-sample rows: {len(oos_all):,}", flush=True)

    results = {"generated_utc": datetime.now(timezone.utc).isoformat(),
               "universe_symbols": len(universe),
               "oos_rows": int(len(oos_all)),
               "min_train_bars": MIN_TRAIN, "refit_step": STEP,
               "overall": {}, "by_asset_class": {}, "by_symbol_logit": []}

    for col in [c for c in oos_all.columns if c.startswith("p_")]:
        results["overall"][col] = score(oos_all, col)
    for cls, d in oos_all.groupby("asset_class"):
        results["by_asset_class"][cls] = {
            "n_symbols": int(d["symbol"].nunique()),
            "logit": score(d, "p_logit"),
        }
        if "p_hgb" in d:
            results["by_asset_class"][cls]["hgb"] = score(d, "p_hgb")
    for sym, d in oos_all.groupby("symbol"):
        s = score(d, "p_logit")
        if s.get("n", 0) >= 200:
            results["by_symbol_logit"].append({"symbol": sym, **s})
    results["by_symbol_logit"].sort(key=lambda r: r.get("auc") or 0, reverse=True)

    latest.sort(key=lambda r: abs(r["p_up_next_bar"] - 0.5), reverse=True)
    results["live_predictions"] = latest[:25]

    os.makedirs(REPORTS, exist_ok=True)
    out = os.path.join(REPORTS, f"ml_direction_walkforward_{datetime.now(timezone.utc):%Y-%m-%d}.json")
    with open(out, "w") as fh:
        json.dump(results, fh, indent=2)

    print("\n=== pooled out-of-sample ===")
    for k, v in results["overall"].items():
        print(f"{k:16s} n={v.get('n')} acc={v.get('accuracy')} auc={v.get('auc')} "
              f"brier={v.get('brier')} pnl={v.get('mean_daily_pnl_bp')}bp t={v.get('pnl_t_stat')}")
    print("\n=== by asset class (logit) ===")
    for cls, v in results["by_asset_class"].items():
        l = v["logit"]
        print(f"{cls:8s} symbols={v['n_symbols']:3d} n={l.get('n')} acc={l.get('accuracy')} "
              f"auc={l.get('auc')} pnl={l.get('mean_daily_pnl_bp')}bp t={l.get('pnl_t_stat')}")
    print("\n=== top 10 live guesses (most confident) ===")
    for r in latest[:10]:
        print(f"{r['symbol']:14s} {r['asset_class']:7s} as_of={r['as_of']} "
              f"p_up={r['p_up_next_bar']:.3f} -> {r['signal']}")
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
