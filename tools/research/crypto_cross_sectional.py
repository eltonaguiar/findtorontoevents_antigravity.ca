#!/usr/bin/env python3
"""Cross-sectional crypto: does ranking symbols beat timing one symbol?

Two books, identical construction, identical costs, same 60/40 split:
  A  rank_momentum   — rank by trailing return, long top third / short bottom third
  B  pooled_ml       — one model trained on ALL symbols pooled, with cross-sectional
                       rank features, scores each symbol at each rebalance
Book: long top third / short bottom third, equal weight, hold h bars, rebalance every
h bars (non-overlapping), 10 bp per leg (20 bp round trip).
Benchmark: equal-weight universe over the same holding periods (beta is not skill).

Nothing here is tuned per symbol; the point is whether a cross-section carries signal the
time-series models in predictability_matrix.py could not find.

Run: /usr/bin/python3 tools/research/crypto_cross_sectional.py
Writes research/CRYPTO_CROSS_SECTIONAL_2026-11-30.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INTRA = REPO_ROOT / "data/cache/intraday"
OUT = REPO_ROOT / "research"

SEED = 20261130
HORIZON = 4              # 4 x 4h = 16h hold
COST_PAIR = 0.0020       # 20 bp round trip
COST_LEG = 0.0010
MOM_LOOKBACKS = (3, 18, 72)
MIN_SYMBOLS = 10


def load_panel() -> pd.DataFrame:
    cols = {}
    for f in sorted(INTRA.glob("*USDT_1h.csv")):
        sym = f.stem[:-len("_1h")]
        try:
            df = pd.read_csv(f, usecols=["Date", "Close", "Volume"])
        except Exception:
            continue
        df["Date"] = pd.to_datetime(df["Date"], utc=True, errors="coerce")
        s = (df.dropna().drop_duplicates("Date").set_index("Date")["Close"]
               .sort_index().astype(float))
        if len(s) < 1000:
            continue
        r = s.resample("4h", label="left", closed="left").last().dropna()
        if len(r) >= 1200:
            cols[sym] = r
    return pd.DataFrame(cols).sort_index()


def per_symbol_features(px: pd.DataFrame) -> dict[str, pd.DataFrame]:
    lp = np.log(px)
    r1 = lp.diff()
    f = {}
    f["ret1"] = r1
    f["ret3"] = lp.diff(3)
    f["ret6"] = lp.diff(6)
    f["ret18"] = lp.diff(18)
    f["ret72"] = lp.diff(72)
    f["vol18"] = r1.rolling(18).std()
    f["vol72"] = r1.rolling(72).std()
    f["vol_ratio"] = f["vol18"] / f["vol72"]
    f["zscore72"] = (lp - lp.rolling(72).mean()) / lp.rolling(72).std()
    f["dist_ma72"] = px / px.rolling(72).mean() - 1.0
    return f


def cross_sectional(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.rank(axis=1, pct=True)


def build_dataset(px: pd.DataFrame):
    feats = per_symbol_features(px)
    # cross-sectional ranks of the same features, computed per timestamp across symbols
    for k in ("ret3", "ret6", "ret18", "ret72", "vol18"):
        feats[f"xs_{k}"] = cross_sectional(feats[k])
    fwd = np.log(px).shift(-HORIZON) - np.log(px)          # forward h-bar log return
    names = sorted(feats)
    long_rows = []
    for t in px.index:
        for s in px.columns:
            row = {"ts": t, "sym": s, "fwd": fwd.at[t, s]}
            for k in names:
                row[k] = feats[k].at[t, s]
            long_rows.append(row)
    d = pd.DataFrame(long_rows)
    d = d.dropna()
    # cross-sectional demeaned label: did it beat the average symbol that day?
    d["fwd_xs"] = d["fwd"] - d.groupby("ts")["fwd"].transform("mean")
    return d, names


def book_from_scores(d: pd.DataFrame, score_col: str, label_col: str = "fwd") -> pd.Series:
    """Long top third / short bottom third per timestamp; net of 20 bp."""
    out = {}
    for ts, g in d.groupby("ts"):
        if len(g) < MIN_SYMBOLS:
            continue
        lo, hi = g[score_col].quantile(1 / 3), g[score_col].quantile(2 / 3)
        top = g[g[score_col] >= hi][label_col]
        bot = g[g[score_col] <= lo][label_col]
        if len(top) < 3 or len(bot) < 3:
            continue
        out[ts] = {"ls": float(top.mean() - bot.mean() - COST_PAIR),
                   "long": float(top.mean() - COST_LEG),
                   "universe": float(g[label_col].mean()),
                   "long_excess": float(top.mean() - g[label_col].mean() - COST_LEG),
                   "n": int(len(g))}
    return pd.DataFrame(out).T.sort_index()


def stats(x: pd.Series) -> dict:
    x = x.dropna().to_numpy(float)
    if len(x) < 10:
        return {"n": len(x), "mean": None, "t": None}
    sd = x.std(ddof=1)
    t = float(x.mean() / (sd / np.sqrt(len(x)))) if sd > 0 else 0.0
    per_year = 6 * 365 / HORIZON          # 4h bars -> 6/day
    return {"n": int(len(x)), "mean_bp": round(float(x.mean()) * 1e4, 2),
            "t": round(t, 3), "sharpe_ann": round(float(x.mean() / sd * np.sqrt(per_year)), 2)
            if sd > 0 else None,
            "cum_pct": round(float(np.prod(1 + x) - 1) * 100, 2)}


def split(ts_index: pd.Index) -> tuple[pd.Index, pd.Index]:
    n = len(ts_index)
    cut = int(n * 0.6)
    return ts_index[:cut - 1], ts_index[cut:]     # purge one rebalance


def main() -> int:
    px = load_panel()
    if px.empty or px.shape[1] < 8:
        print("panel too small", file=sys.stderr)
        return 1
    d, feats = build_dataset(px)
    dates = pd.Index(sorted(d["ts"].unique()))
    is_idx, oos_idx = split(dates)
    print(f"panel: {px.shape[1]} symbols x {len(px)} 4h bars | rows {len(d)} | "
          f"rebalances IS {len(is_idx)} OOS {len(oos_idx)}", file=sys.stderr)

    results = {}

    # ---- A: cross-sectional momentum (no ML) ----
    for L in MOM_LOOKBACKS:
        d[f"mom_{L}"] = d[f"xs_ret{L}"]
        book = book_from_scores(d, f"mom_{L}")
        results[f"rank_momentum_L{L}"] = {
            leg: {"is": stats(book.loc[book.index.isin(is_idx), leg]),
                  "oos": stats(book.loc[book.index.isin(oos_idx), leg])}
            for leg in ("ls", "long", "universe", "long_excess")}
        results[f"rank_momentum_L{L}"]["combined"] = stats(book["ls"])

    # ---- B: pooled cross-symbol model, time-based walk-forward folds ----
    X = d[feats + [f"xs_ret{L}" for L in MOM_LOOKBACKS]].to_numpy(float)
    y = (d["fwd_xs"] > 0).astype(int).to_numpy()
    ts = d["ts"].to_numpy()
    preds = np.full(len(d), np.nan)
    folds = []
    for lo, hi in ((0.55, 0.70), (0.70, 0.85), (0.85, 1.00)):
        start = dates[int(len(dates) * lo)]
        end = dates[min(len(dates) - 1, int(len(dates) * hi))]
        train_mask = ts < dates[max(0, int(len(dates) * lo) - 1)]
        test_mask = (ts >= start) & (ts <= end)
        if train_mask.sum() < 2000 or test_mask.sum() < 300:
            continue
        m = HistGradientBoostingClassifier(max_iter=80, max_depth=3, learning_rate=0.06,
                                           min_samples_leaf=50, random_state=SEED)
        m.fit(X[train_mask], y[train_mask])
        preds[test_mask] = m.predict_proba(X[test_mask])[:, 1]
        folds.append({"test_start": str(pd.Timestamp(start)), "n_train": int(train_mask.sum()),
                      "n_test": int(test_mask.sum()),
                      "auc": round(float(roc_auc_score(y[test_mask], preds[test_mask])), 4)})
    scored = d.assign(score=preds).dropna(subset=["score"])
    if scored.empty:
        print("no OOS predictions", file=sys.stderr)
        return 1
    book_b = book_from_scores(scored, "score")
    results["pooled_ml"] = {
        "folds": folds,
        "auc_pooled_oos": round(float(roc_auc_score(
            (scored["fwd_xs"] > 0).astype(int), scored["score"])), 4),
        "book": {leg: stats(book_b[leg]) for leg in ("ls", "long", "universe", "long_excess")},
    }

    payload = {
        "task": "CRYPTO_CROSS_SECTIONAL",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "design": {"symbols": int(px.shape[1]), "bars_4h": int(len(px)),
                   "hold_bars": HORIZON, "cost_pair_bps": COST_PAIR * 1e4,
                   "rebalances_is": int(len(is_idx)), "rebalances_oos": int(len(oos_idx)),
                   "label": "pooled model predicts fwd return minus the cross-sectional mean"},
        "results": results,
        "verdict_note": "net-of-cost bp per rebalance; a pass needs |t|>=2.8 in both halves "
                        "and long_excess>0 out of sample",
    }
    (OUT / "CRYPTO_CROSS_SECTIONAL_2026-11-30.json").write_text(
        json.dumps(payload, indent=2, default=str))

    for k, v in results.items():
        if k == "pooled_ml":
            print(f"\n{k}: pooled OOS AUC {v['auc_pooled_oos']} folds {[f['auc'] for f in v['folds']]}")
            for leg in ("ls", "long_excess", "universe"):
                print(f"   {leg:12s} {v['book'][leg]}")
        else:
            print(f"\n{k}: LS IS {v['ls']['is']['mean_bp']}bp t{v['ls']['is']['t']} | "
                  f"OOS {v['ls']['oos']['mean_bp']}bp t{v['ls']['oos']['t']} | "
                  f"combined {v['combined']['mean_bp']}bp t{v['combined']['t']} "
                  f"Sharpe {v['combined']['sharpe_ann']}")
            print(f"   long_excess OOS {v['long_excess']['oos']['mean_bp']}bp "
                  f"t{v['long_excess']['oos']['t']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
