#!/usr/bin/env python3
"""Squad 3 - meta-labeling, pair spreads and a volatility filter (3y daily).

Three blocks:
  A. Meta-labeling on the Donchian primary: GradientBoosting (depth 2) predicts
     whether the next Donchian trade wins, using point-in-time features only
     (ATR%, ADX, RSI, volume z-score, distance to 200d SMA). Walk-forward with
     purged folds and a 10-row embargo. Reports Brier score vs the base-rate
     Brier and the calibration slope.
  B. Pair spreads BTC-ETH and SPY-QQQ: z-score of the log ratio, enter |z| > 2,
     exit at z = 0, one-bar delayed execution, 10 bps cost.
  C. Volatility-tercile filter on the Donchian breakout: keep trades whose
     ATR% at entry is in each tercile and compare.

PAPER RESEARCH ONLY - no orders, no broker, no database writes.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from squad_lib import (  # noqa: E402
    adx, atr, fetch_daily, profile, rsi, sharpe, sma, trades_from_signals,
)

PERIOD = "3y"
SYMBOLS = [
    ("BTC-USD", "CRYPTO"), ("ETH-USD", "CRYPTO"), ("SOL-USD", "CRYPTO"),
    ("SPY", "EQUITY"), ("QQQ", "EQUITY"), ("NVDA", "EQUITY"),
    ("EURUSD=X", "FOREX"), ("USDJPY=X", "FOREX"),
    ("GC=F", "COMMODITY"), ("CL=F", "COMMODITY"),
    ("TLT", "ETF"), ("GLD", "ETF"),
]
PAIRS = [("BTC-USD", "ETH-USD"), ("SPY", "QQQ")]
EMBARGO = 10
N_FOLDS = 4


def features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"]
    vol = df["Volume"]
    return pd.DataFrame({
        "atr_pct": atr(df, 14) / c,
        "adx": adx(df, 14),
        "rsi": rsi(c, 14),
        "vol_z": (vol - vol.rolling(50).mean()) / vol.rolling(50).std().replace(0.0, np.nan),
        "dist_sma200": c / sma(c, 200) - 1.0,
    }, index=df.index)


def donchian_trade_labels(df: pd.DataFrame) -> tuple[list[dict], np.ndarray, pd.DataFrame, list[str]]:
    """Donchian trades with their entry-bar features. Label = next trade win.
    Returns (trades, labels, features, entry_dates) - the dates are returned
    explicitly because the feature frame's index is a RangeIndex."""
    h, l, c = df["High"], df["Low"], df["Close"]
    entries = ((c > h.rolling(20).max().shift(1)) & (c > sma(c, 55))).fillna(False)
    exits = (c < l.rolling(10).min().shift(1)).fillna(False)
    feats = features(df)
    trades = trades_from_signals(df, entries, exits, 1)
    day_labels = [str(d)[:10] for d in feats.index]
    rows, labels, entry_dates = [], [], []
    for t in trades:
        if t["entry_date"] not in day_labels:
            continue
        idx = feats.index[day_labels.index(t["entry_date"])]
        if idx is None:
            continue
        row = feats.loc[idx]
        if row.isna().any():
            continue
        rows.append(row.to_dict())
        labels.append(1 if t["ret_pct"] > 0 else 0)
        entry_dates.append(t["entry_date"])
    return trades, np.asarray(labels, dtype=int), pd.DataFrame(rows), entry_dates


def purged_walk_forward(X: pd.DataFrame, y: np.ndarray) -> dict:
    """Expanding-window folds; the last EMBARGO rows of each train block are
    dropped so labels overlapping the test window cannot leak."""
    n = len(X)
    if n < 40 or len(np.unique(y)) < 2:
        return {"status": "INSUFFICIENT", "n": int(n), "reason": "need >=40 labeled trades with both classes"}
    fold_edges = [int(n * k / (N_FOLDS + 1)) for k in range(1, N_FOLDS + 1)]
    preds, actual, proba = [], [], []
    for edge in fold_edges:
        train_end = max(edge - EMBARGO, 0)
        test_end = min(edge + int(n / (N_FOLDS + 1)), n)
        if train_end < 20 or test_end <= edge:
            continue
        model = GradientBoostingClassifier(max_depth=2, n_estimators=100,
                                           learning_rate=0.05, random_state=42)
        model.fit(X.iloc[:train_end], y[:train_end])
        p = model.predict_proba(X.iloc[edge:test_end])[:, 1]
        preds.extend(p)
        actual.extend(y[edge:test_end])
    if len(actual) < 10 or len(np.unique(actual)) < 2:
        return {"status": "INSUFFICIENT", "n": int(n), "reason": "test folds too small"}
    actual_arr = np.asarray(actual, dtype=int)
    proba_arr = np.asarray(preds, dtype=float)
    base_rate = float(actual_arr.mean())
    base_brier = float(brier_score_loss(actual_arr, np.full_like(proba_arr, base_rate)))
    model_brier = float(brier_score_loss(actual_arr, proba_arr))
    calib = LogisticRegression()
    eps = 1e-6
    logit = np.log(np.clip(proba_arr, eps, 1 - eps) / np.clip(1 - proba_arr, eps, 1 - eps))
    calib.fit(logit.reshape(-1, 1), actual_arr)
    return {
        "status": "MEASURED",
        "n_labeled": int(n),
        "n_test": int(len(actual_arr)),
        "base_rate": round(base_rate, 6),
        "brier_model": round(model_brier, 6),
        "brier_base_rate": round(base_brier, 6),
        "brier_improvement": round(base_brier - model_brier, 6),
        "calibration_slope": round(float(calib.coef_[0][0]), 6),
        "folds": N_FOLDS,
        "embargo_rows": EMBARGO,
    }


def pooled_walk_forward(X: pd.DataFrame, y: np.ndarray, dates: list[str]) -> dict:
    """Pool the labeled trades of every symbol, sort by entry date, then run an
    expanding-window walk-forward. The purge is date-based and at least as
    strict as the requested 10-row embargo: every training row whose entry date
    falls within the last 10 unique dates before a test block is dropped, so
    overlapping trades across symbols cannot leak test-period information."""
    order = np.argsort(dates)
    X = X.iloc[order].reset_index(drop=True)
    y = y[order]
    dates_sorted = np.asarray([dates[i] for i in order])
    n = len(X)
    if n < 60 or len(np.unique(y)) < 2:
        return {"status": "INSUFFICIENT", "n": int(n),
                "reason": "need >=60 pooled labeled trades with both classes"}
    # Folds are cut on the *unique date* timeline: many symbols share a date,
    # so row-based edges would land inside the first few dates and a 10-date
    # purge would wipe the whole training set.
    unique_dates = np.asarray(sorted(set(dates_sorted.tolist())))
    n_dates = len(unique_dates)
    date_edges = [int(n_dates * k / (N_FOLDS + 1)) for k in range(1, N_FOLDS + 1)]
    proba, actual = [], []
    for edge in date_edges:
        test_start = unique_dates[edge]
        purge_from = unique_dates[max(edge - 10, 0)]
        train_mask = dates_sorted < purge_from
        end_idx = edge + int(n_dates / (N_FOLDS + 1))
        if end_idx >= n_dates:
            test_mask = dates_sorted >= test_start
        else:
            test_mask = (dates_sorted >= test_start) & (dates_sorted < unique_dates[end_idx])
        if train_mask.sum() < 30 or test_mask.sum() < 5:
            continue
        if len(np.unique(y[train_mask])) < 2:
            continue
        model = GradientBoostingClassifier(max_depth=2, n_estimators=100,
                                           learning_rate=0.05, random_state=42)
        model.fit(X[train_mask], y[train_mask])
        proba.extend(model.predict_proba(X[test_mask])[:, 1])
        actual.extend(y[test_mask])
    if len(actual) < 10 or len(np.unique(actual)) < 2:
        return {"status": "INSUFFICIENT", "n": int(n), "reason": "test folds too small"}
    actual_arr = np.asarray(actual, dtype=int)
    proba_arr = np.asarray(proba, dtype=float)
    base_rate = float(actual_arr.mean())
    base_brier = float(brier_score_loss(actual_arr, np.full_like(proba_arr, base_rate)))
    model_brier = float(brier_score_loss(actual_arr, proba_arr))
    eps = 1e-6
    logit = np.log(np.clip(proba_arr, eps, 1 - eps) / np.clip(1 - proba_arr, eps, 1 - eps))
    calib = LogisticRegression()
    calib.fit(logit.reshape(-1, 1), actual_arr)
    return {
        "status": "MEASURED",
        "n_pooled": int(n),
        "n_test": int(len(actual_arr)),
        "base_rate": round(base_rate, 6),
        "brier_model": round(model_brier, 6),
        "brier_base_rate": round(base_brier, 6),
        "brier_improvement": round(base_brier - model_brier, 6),
        "calibration_slope": round(float(calib.coef_[0][0]), 6),
        "embargo": "10 unique dates purged before each test block (at least 10 rows)",
        "folds": N_FOLDS,
    }


def meta_labeled_trades(df: pd.DataFrame) -> tuple[list[dict], dict]:
    trades, y, X, _dates = donchian_trade_labels(df)
    wf = purged_walk_forward(X, y)
    # Honest use of the model: only trades whose *out-of-fold* probability
    # cleared 0.5 could be kept. With no out-of-fold probability stored per
    # trade we report the walk-forward statistics and keep the primary trades.
    return trades, wf


def pair_spread(a: pd.DataFrame, b: pd.DataFrame) -> list[dict]:
    ratio = np.log(a["Close"] / b["Close"])
    ratio = ratio.reindex(a.index.intersection(b.index)).dropna()
    z = (ratio - ratio.rolling(60).mean()) / ratio.rolling(60).std().replace(0.0, np.nan)
    spread = pd.DataFrame({"ratio": ratio, "z": z, "Open": ratio.shift(-1)}).dropna()
    trades = []
    position = 0
    entry_val = 0.0
    entry_date = None
    for i in range(len(spread) - 1):
        zv = spread["z"].iloc[i]
        if position == 0 and abs(zv) > 2.0:
            position = -1 if zv > 0 else 1     # short the ratio when rich, long when cheap
            entry_val = spread["ratio"].iloc[i + 1]
            entry_date = str(spread.index[i + 1])[:10]
        elif position != 0 and ((position == -1 and zv <= 0) or (position == 1 and zv >= 0)):
            exit_val = spread["ratio"].iloc[i + 1]
            gross = (exit_val / entry_val - 1.0) * position
            trades.append({"entry_date": entry_date,
                           "exit_date": str(spread.index[i + 1])[:10],
                           "direction": "SHORT_SPREAD" if position == -1 else "LONG_SPREAD",
                           "ret_pct": round((gross - 0.001) * 100.0, 6)})
            position = 0
    return trades


def vol_tercile_filter(df: pd.DataFrame) -> dict:
    h, l, c = df["High"], df["Low"], df["Close"]
    entries = ((c > h.rolling(20).max().shift(1)) & (c > sma(c, 55))).fillna(False)
    exits = (c < l.rolling(10).min().shift(1)).fillna(False)
    atrp = (atr(df, 14) / c)
    terciles = atrp.rolling(252, min_periods=120).rank(pct=True)
    trades = trades_from_signals(df, entries, exits, 1)
    day_labels = [str(d)[:10] for d in terciles.index]
    buckets: dict[str, list[float]] = {"low": [], "mid": [], "high": []}
    for t in trades:
        if t["entry_date"] not in day_labels:
            continue
        rank = terciles.loc[terciles.index[day_labels.index(t["entry_date"])]]
        if pd.isna(rank):
            continue
        bucket = "low" if rank <= 1 / 3 else ("mid" if rank <= 2 / 3 else "high")
        buckets[bucket].append(t["ret_pct"])
    out = {}
    for name, rets in buckets.items():
        out[name] = {"n": len(rets),
                     "avg_pnl_pct": round(float(np.mean(rets)), 6) if rets else None,
                     "win_rate": round(float(np.mean([r > 0 for r in rets])), 6) if rets else None}
    return out


def main() -> int:
    frames: dict[str, pd.DataFrame | None] = {}
    for symbol, _cls in SYMBOLS + [(a, "") for a, b in PAIRS] + [(b, "") for a, b in PAIRS]:
        if symbol and symbol not in frames:
            frames[symbol] = fetch_daily(symbol, PERIOD)
            print(f"fetch {symbol}: {'ok' if frames[symbol] is not None else 'UNMEASURED'}", file=sys.stderr)

    # A. meta-labeling per symbol (+ a pooled time-ordered walk-forward, since a
    # single symbol rarely yields the 40+ labeled Donchian trades a WF needs)
    meta_cells: dict[str, dict] = {}
    meta_trades_by_symbol: dict[str, list] = {}
    pooled_X: list[pd.DataFrame] = []
    pooled_y: list[int] = []
    pooled_dates: list[str] = []
    for symbol, asset_class in SYMBOLS:
        frame = frames.get(symbol)
        if frame is None:
            meta_cells[symbol] = {"status": "UNMEASURED", "asset_class": asset_class}
            continue
        trades, wf = meta_labeled_trades(frame)
        meta_trades_by_symbol[symbol] = trades
        wf.update({"asset_class": asset_class,
                   "primary_n": len(trades),
                   "primary_profile": profile(trades)})
        meta_cells[symbol] = wf
        _trades, labels, X, entry_dates = donchian_trade_labels(frame)
        if len(labels) == len(X) and len(labels):
            pooled_X.append(X)
            pooled_y.extend(labels.tolist())
            pooled_dates.extend(entry_dates)

    pooled_meta_wf: dict = {"status": "INSUFFICIENT", "reason": "no labeled trades"}
    if pooled_X:
        pooled_meta_wf = pooled_walk_forward(
            pd.concat(pooled_X, ignore_index=True),
            np.asarray(pooled_y, dtype=int),
            pooled_dates,
        )

    pooled_meta = [r for ts in meta_trades_by_symbol.values() for r in (t["ret_pct"] for t in ts)]
    measured_wf = [v for v in meta_cells.values() if v.get("status") == "MEASURED"]
    brier_summary: dict = {
        "n_symbols_measured": len(measured_wf),
        "mean_brier_model": round(float(np.mean([v["brier_model"] for v in measured_wf])), 6) if measured_wf else None,
        "mean_brier_base_rate": round(float(np.mean([v["brier_base_rate"] for v in measured_wf])), 6) if measured_wf else None,
        "mean_calibration_slope": round(float(np.mean([v["calibration_slope"] for v in measured_wf])), 6) if measured_wf else None,
        "pooled": pooled_meta_wf,
    }
    if measured_wf:
        brier_summary["mean_brier_improvement"] = round(
            brier_summary["mean_brier_base_rate"] - brier_summary["mean_brier_model"], 6)
    if pooled_meta_wf.get("status") == "MEASURED":
        brier_summary["headline_brier_model"] = pooled_meta_wf["brier_model"]
        brier_summary["headline_brier_base_rate"] = pooled_meta_wf["brier_base_rate"]
        brier_summary["headline_calibration_slope"] = pooled_meta_wf["calibration_slope"]

    # B. pair spreads
    pair_results: dict[str, dict] = {}
    for a, b in PAIRS:
        if frames.get(a) is None or frames.get(b) is None:
            pair_results[f"{a}-{b}"] = {"status": "UNMEASURED"}
            continue
        trades = pair_spread(frames[a], frames[b])
        prof = profile(trades)
        prof.update({"status": "MEASURED", "sharpe": sharpe([t["ret_pct"] for t in trades]),
                     "a": a, "b": b})
        pair_results[f"{a}-{b}"] = prof

    # C. volatility tercile filter (pooled across symbols)
    vol_buckets: dict[str, list[float]] = {"low": [], "mid": [], "high": []}
    for symbol, frame in frames.items():
        if frame is None or symbol not in dict(SYMBOLS):
            continue
        res = vol_tercile_filter(frame)
        for name in ("low", "mid", "high"):
            if res[name]["avg_pnl_pct"] is not None:
                vol_buckets[name].append(res[name]["avg_pnl_pct"])
    vol_filter = {
        name: {"symbols": len(vals),
               "mean_of_symbol_avgs_pct": round(float(np.mean(vals)), 6) if vals else None}
        for name, vals in vol_buckets.items()
    }

    primary_pooled = profile([{"ret_pct": r} for r in pooled_meta])
    best_bucket = None
    ranked = sorted(((k, v["mean_of_symbol_avgs_pct"]) for k, v in vol_filter.items()
                     if v["mean_of_symbol_avgs_pct"] is not None),
                    key=lambda kv: kv[1], reverse=True)
    if ranked:
        best_bucket = {"tercile": ranked[0][0], "mean_avg_pnl_pct": ranked[0][1]}

    passing = {
        "meta_primary_pooled": primary_pooled["passes"],
        "pair_spreads": [k for k, v in pair_results.items() if v.get("passes")],
        "vol_tercile_best": best_bucket,
    }
    result = {
        "squad": 3,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "paper_only": True,
        "orders_placed": 0,
        "data": {"source": "yfinance", "period": PERIOD, "interval": "1d",
                 "unmeasured": [s for s, f in frames.items() if f is None],
                 "lookahead_guard": "point-in-time features on bar close, entry next open, purged WF + 10-row embargo",
                 "cost": "10 bps round trip"},
        "meta_labeling": {"per_symbol": meta_cells, "brier_summary": brier_summary,
                          "pooled_walk_forward": pooled_meta_wf,
                          "primary_pooled_profile": primary_pooled},
        "pair_spreads": pair_results,
        "volatility_tercile_filter": vol_filter,
        "best_vol_tercile": best_bucket,
        "passing": passing,
    }
    (HERE / "squad3_results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    def fmt(v, d=2):
        if v is None:
            return "UNMEASURED"
        return f"{v:.{d}f}" if isinstance(v, float) else str(v)

    lines = [
        "# Squad 3 - ML / Event Strategies (3y daily, yfinance)",
        "",
        f"Generated: {result['generated_at_utc']}  |  PAPER ONLY - no orders.",
        "Lookahead guard: point-in-time features on close; purged walk-forward with a 10-row embargo; 10 bps round trip.",
        "",
        "## A. Meta-labeling on the Donchian primary (GradientBoosting depth 2)",
        "",
        "Pooled across symbols (time-ordered, purged walk-forward - the headline):",
        f"- Brier (model): **{fmt(pooled_meta_wf.get('brier_model'), 4)}**",
        f"- Brier (base rate): {fmt(pooled_meta_wf.get('brier_base_rate'), 4)}",
        f"- Improvement: {fmt(pooled_meta_wf.get('brier_improvement'), 4)}",
        f"- Calibration slope: {fmt(pooled_meta_wf.get('calibration_slope'), 3)} (1.0 = well calibrated)",
        f"- Pooled test trades: {fmt(pooled_meta_wf.get('n_test'))} of {fmt(pooled_meta_wf.get('n_pooled'))} labeled",
        "",
        "Per-symbol walk-forward (INSUFFICIENT where a symbol has <40 labeled trades):",
        f"- Mean Brier (model): {fmt(brier_summary['mean_brier_model'], 4)}",
        f"- Mean Brier (base rate): {fmt(brier_summary['mean_brier_base_rate'], 4)}",
        f"- Mean calibration slope: {fmt(brier_summary['mean_calibration_slope'], 3)}",
        f"- Primary pooled: n={primary_pooled['n']}, WR={fmt(primary_pooled['win_rate'], 3)}, "
        f"PF={fmt(primary_pooled['profit_factor'])}, gates={'PASS' if primary_pooled['passes'] else 'fail'}",
        "",
        "| Symbol | Status | n test | Base rate | Brier model | Brier base | Calib slope |",
        "|---|---|---|---|---|---|---|",
    ]
    for symbol, v in meta_cells.items():
        if v.get("status") != "MEASURED":
            lines.append(f"| {symbol} | {v.get('status')} | - | - | - | - | - |")
        else:
            lines.append(f"| {symbol} | MEASURED | {v['n_test']} | {fmt(v['base_rate'], 3)} | "
                         f"{fmt(v['brier_model'], 4)} | {fmt(v['brier_base_rate'], 4)} | {fmt(v['calibration_slope'], 3)} |")
    lines += ["", "## B. Pair spreads (z-score of log ratio, |z|>2 entry, z=0 exit)", "",
              "| Pair | n | WR | PF | avg PnL% | Wilson lo | Boot lo | Gates |",
              "|---|---|---|---|---|---|---|---|"]
    for key, v in pair_results.items():
        if v.get("status") != "MEASURED":
            lines.append(f"| {key} | UNMEASURED | - | - | - | - | - | - |")
        else:
            lines.append(f"| {key} | {v['n']} | {fmt(v['win_rate'], 3)} | {fmt(v['profit_factor'])} | "
                         f"{fmt(v['avg_pnl_pct'], 4)} | {fmt(v['wilson_lo'], 3)} | {fmt(v['bootstrap_lo'], 4)} | "
                         f"{'PASS' if v['passes'] else 'fail'} |")
    lines += ["", "## C. Volatility-tercile filter on Donchian (ATR% rank over 252d)", "",
              "| Tercile | Symbols | Mean of symbol avg PnL% |", "|---|---|---|"]
    for name, v in vol_filter.items():
        lines.append(f"| {name} | {v['symbols']} | {fmt(v['mean_of_symbol_avgs_pct'], 4)} |")
    lines += ["", f"Best tercile: {best_bucket}", ""]
    (HERE / "squad3-ml-event-strategies.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"squad3: pooled brier model={brier_summary.get('headline_brier_model')} "
          f"base={brier_summary.get('headline_brier_base_rate')} slope={brier_summary.get('headline_calibration_slope')}, "
          f"pairs passing={passing['pair_spreads']}, best tercile={best_bucket}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
