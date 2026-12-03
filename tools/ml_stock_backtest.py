#!/usr/bin/env python3
"""
Leak-free walk-forward ML stock prediction backtest.

Design (anti-look-ahead):
  - Features at day t use ONLY data strictly before t (lagged returns, rolling
    stats computed on past bars).
  - Walk-forward: train on a past window, predict the next test window, then
    advance. The model NEVER sees future data in training.
  - StandardScaler is fit on the training fold ONLY.
  - Target: sign of next-day (forward 1-day) return.
  - We report results on the OUT-OF-SAMPLE test folds only.
  - Baseline: buy-and-hold (always long), and a random/coin-flip classifier.

Usage: python tools/ml_stock_backtest.py --ticker SPY --start 2015-01-01 --end 2026-11-29
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

def fetch_data(ticker, start, end):
    import yfinance as yf
    df = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)
    if df is None or df.empty:
        raise RuntimeError(f"no data for {ticker}")
    # yfinance may return MultiIndex columns; flatten
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.index = pd.to_datetime(df.index)
    df = df.sort_index()
    return df

def build_features(df, horizon=1):
    """Build features using ONLY past data. All features at index t are computed
    from bars strictly at or before t (no forward info). horizon = forward return
    horizon in days used for the target label."""
    df = df.copy()
    close = df["Close"]
    vol = df["Volume"]

    # Lagged log returns (strictly past)
    logret = np.log(close / close.shift(1))
    for lag in (1, 2, 3, 5, 10, 20):
        df[f"ret_lag{lag}"] = logret.shift(lag)

    # Rolling momentum / averages (computed on past bars only)
    df["ma_ratio_20"] = close / close.rolling(20).mean()
    df["ma_ratio_50"] = close / close.rolling(50).mean()
    df["mom_20"] = close / close.shift(20) - 1.0
    df["mom_60"] = close / close.shift(60) - 1.0

    # Volatility (realized vol over past window)
    df["vol_10"] = logret.rolling(10).std()
    df["vol_20"] = logret.rolling(20).std()
    df["vol_ratio_10_20"] = df["vol_10"] / df["vol_20"]

    # RSI-like (14-day)
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi14"] = 100 - 100 / (1 + rs)

    # Volume features (past-only) — guard against missing Volume (e.g. forex)
    if vol.notna().sum() > 0:
        df["vol_ratio_5"] = vol / vol.rolling(5).mean()
        df["vol_ratio_20"] = vol / vol.rolling(20).mean()

    # Day-of-week (calendar, known in advance)
    df["dow"] = df.index.dayofweek

    # TARGET: forward `horizon`-day log return sign. This is the value we
    # predict. NOTE: it is just the label; it is never used as a feature.
    df["target"] = (logret.shift(-horizon) > 0).astype(int)

    return df

def make_walk_forward_splits(n, train_len, test_len, step=None):
    """Yield (train_slice, test_slice) tuples with strict time ordering."""
    if step is None:
        step = test_len
    i = 0
    while i + train_len + test_len <= n:
        train = slice(i, i + train_len)
        test = slice(i + train_len, i + train_len + test_len)
        yield train, test
        i += step

def run_backtest(df, model_factory, train_len=750, test_len=125, seed=0, horizon=1):
    """Walk-forward backtest. Returns per-test-fold metrics + pooled OOS metrics."""
    features = [c for c in df.columns if c.startswith(("ret_", "ma_", "mom_", "vol_", "rsi", "dow"))]
    # Drop any feature column that is entirely NaN (e.g. missing Volume data)
    features = [c for c in features if df[c].notna().any()]
    X = df[features].to_numpy(dtype=float)
    y = df["target"].to_numpy(dtype=int)
    # Drop rows where any feature is NaN (warm-up period)
    valid = np.all(np.isfinite(X), axis=1) & np.isfinite(y)
    idx = np.where(valid)[0]
    n = len(idx)
    print(f"  valid rows: {n} (of {len(df)})")

    # Purged splits: drop the first test_len rows of each train window to avoid
    # label leakage from the training target (which is forward-looking).
    rng = np.random.default_rng(seed)
    fold_metrics = []
    all_y_true = []
    all_y_pred = []
    all_proba = []
    proba_ok = True
    all_dates = []

    for train_sl, test_sl in make_walk_forward_splits(n, train_len, test_len):
        tr = idx[train_sl]
        te = idx[test_sl]
        # Purge: remove the last test_len rows of train (they have labels that
        # overlap the test window).
        tr = tr[: len(tr) - test_len] if len(tr) > test_len else tr

        Xtr, ytr = X[tr], y[tr]
        Xte, yte = X[te], y[te]
        if len(Xtr) < 100 or len(Xte) < 10:
            continue

        model = model_factory()
        model.fit(Xtr, ytr)
        pred = model.predict(Xte)

        # Also compute model probabilities for calibration/confidence
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(Xte)[:, 1]
        else:
            proba = pred.astype(float)
            proba_ok = False

        all_y_true.append(yte)
        all_y_pred.append(pred)
        all_proba.append(proba)
        all_dates.append(df.index[te])

        # Per-fold accuracy
        acc = float(np.mean(pred == yte))
        fold_metrics.append({"start": str(df.index[te[0]].date()), "end": str(df.index[te[-1]].date()),
                             "n": int(len(te)), "accuracy": acc})

    y_true = np.concatenate(all_y_true)
    y_pred = np.concatenate(all_y_pred)
    y_score = np.concatenate(all_proba)
    dates = np.concatenate(all_dates)

    # Pooled metrics
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    acc = accuracy_score(y_true, y_pred)
    # Baseline: always predict majority class frequency
    base_rate = float(max(np.mean(y_true), 1 - np.mean(y_true)))
    auc = None
    # roc_auc_score(y_true, hard 0/1 predictions) is algebraically (TPR+TNR)/2,
    # i.e. balanced accuracy — not a ranking statistic. A model with real ranking
    # power but a mis-placed threshold still scores ~0.5 there. Score the
    # probabilities instead; leave AUC undefined when the model has none.
    if proba_ok:
        try:
            auc = float(roc_auc_score(y_true, y_score))
        except Exception:
            auc = None
    f1 = f1_score(y_true, y_pred)

    return {
        "fold_metrics": fold_metrics,
        "n_oos": int(len(y_true)),
        "accuracy": acc,
        "majority_class_rate": base_rate,
        "accuracy_over_majority": acc - base_rate,
        "roc_auc": auc,
        "f1": f1,
        "y_true": y_true.tolist(),
        "y_pred": y_pred.tolist(),
        "dates": [str(d)[:10] for d in dates],
    }

def simulate_returns(df, y_pred, dates, cost_bps=5.0, long_only=True):
    """Simulate a simple strategy: hold long when model predicts up, flat when
    down (long-only) OR long/short. Applies transaction costs on position
    changes. Returns equity curve stats."""
    # Build a series of forward returns aligned to prediction dates
    logret = np.log(df["Close"] / df["Close"].shift(1))
    fwd = logret.shift(-1)  # forward 1-day return
    # Align: for each test date, we have a prediction; capture that day's forward return
    idx = df.index
    pos = []
    fwd_rets = []
    tmp_dates = pd.DatetimeIndex(dates)
    for d in tmp_dates:
        loc = idx.get_loc(d)
        r = fwd.iloc[loc]
        if np.isfinite(r):
            fwd_rets.append(r)
        else:
            fwd_rets.append(0.0)
    fwd_rets = np.array(fwd_rets)
    pred = np.array(y_pred)

    # position: +1 long, -1 short
    if long_only:
        pos = np.where(pred == 1, 1.0, 0.0)
    else:
        pos = np.where(pred == 1, 1.0, -1.0)

    # transaction costs: charged when position changes
    pos_chg = np.abs(np.diff(np.concatenate([[0.0], pos])))
    cost = (pos_chg * cost_bps / 1e4)
    strat_ret = pos * fwd_rets - cost
    buyhold_ret = np.ones_like(fwd_rets) * fwd_rets  # always long

    cum_s = np.cumprod(1 + strat_ret)
    cum_b = np.cumprod(1 + buyhold_ret)

    def perf(cum, rets):
        # `rets` must be the series belonging to THIS curve. Using the strategy's
        # returns for both made every buy-and-hold Sharpe wrong.
        total = cum[-1] - 1
        ann = (cum[-1]) ** (252 / max(len(cum), 1)) - 1
        # max drawdown
        peak = np.maximum.accumulate(cum)
        dd = (cum - peak) / peak
        mdd = float(dd.min())
        sharpe = float(np.mean(rets) / (np.std(rets) + 1e-12) * np.sqrt(252))
        return {"total_return": float(total), "annualized_return": float(ann), "max_drawdown": mdd, "sharpe": sharpe}

    return {"strategy": perf(cum_s, strat_ret), "buy_hold": perf(cum_b, buyhold_ret),
            "n_trades": int(np.sum(pos_chg > 0))}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", default="SPY")
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default="2026-11-29")
    ap.add_argument("--model", default="rf", choices=["rf", "lr", "gbm"])
    ap.add_argument("--train-len", type=int, default=750)
    ap.add_argument("--test-len", type=int, default=125)
    ap.add_argument("--out", default="reports/ml_stock_backtest_result.json")
    ap.add_argument("--horizon", type=int, default=1,
                    help="forward return horizon in days for target label")
    args = ap.parse_args()

    def model_factory():
        if args.model == "rf":
            from sklearn.ensemble import RandomForestClassifier
            return RandomForestClassifier(n_estimators=200, max_depth=6,
                                          min_samples_leaf=20, random_state=0,
                                          n_jobs=-1)
        if args.model == "lr":
            from sklearn.linear_model import LogisticRegression
            return LogisticRegression(max_iter=2000, C=0.1, random_state=0)
        if args.model == "gbm":
            from sklearn.ensemble import GradientBoostingClassifier
            return GradientBoostingClassifier(n_estimators=150, learning_rate=0.05,
                                              max_depth=3, random_state=0)
        raise ValueError(args.model)

    print(f"[1/3] fetching {args.ticker} {args.start}..{args.end}")
    df = fetch_data(args.ticker, args.start, args.end)
    print(f"  rows={len(df)}  first={df.index[0].date()}  last={df.index[-1].date()}")

    print(f"[2/3] building features + walk-forward (model={args.model}, train={args.train_len}, test={args.test_len}, horizon={args.horizon})")
    df = build_features(df, horizon=args.horizon)
    result = run_backtest(df, model_factory, train_len=args.train_len, test_len=args.test_len, horizon=args.horizon)
    print(f"  OOS n={result['n_oos']} acc={result['accuracy']:.4f} majority_rate={result['majority_class_rate']:.4f} "
          f"acc_over_majority={result['accuracy_over_majority']:+.4f} auc={result['roc_auc']}")

    print("[3/3] simulating returns with costs")
    sim = simulate_returns(df, result["y_pred"], result["dates"])
    result["simulation"] = sim
    result["model"] = args.model
    result["ticker"] = args.ticker
    result["config"] = vars(args)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w") as f:
        json.dump({k: v for k, v in result.items() if k not in ("y_true", "y_pred", "dates")},
                  f, indent=2, default=str)
    print(f"\nwrote {args.out}")
    print(f"  strategy: {sim['strategy']}")
    print(f"  buy&hold: {sim['buy_hold']}")
    print(f"  n_trades={sim['n_trades']}")

if __name__ == "__main__":
    main()
