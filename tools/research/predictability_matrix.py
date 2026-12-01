#!/usr/bin/env python3
"""Cross-asset multi-horizon predictability matrix (pre-registered).

Protocol: research/prereg_predictability_matrix_2026-11-30.md (sealed before first run).
One pipeline for every series; walk-forward expanding window, 3 contiguous test folds,
purge gap = horizon, and two nulls per cell (base rate, shuffled training labels).

The point is not to find an edge — it is to make "this symbol is predictable" a
claim that can fail. A cell only counts if it clears all four gate items.

Run: /usr/bin/python3 tools/research/predictability_matrix.py
Writes research/PREDICTABILITY_MATRIX_2026-11-30.json and .md
"""
from __future__ import annotations

import json
import os
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
INTRA = REPO_ROOT / "data/cache/intraday"
STOCK = REPO_ROOT / "data/cache/stock_long"
ETF = REPO_ROOT / "data/cache/etf_long"
PANEL = REPO_ROOT / "data/cache/longpanel"
OUT = REPO_ROOT / "research"

SEED = 20261130
HORIZONS_HOURLY = (1, 4)
HORIZONS_DAILY = (1, 2, 3, 5, 7)
FOLDS = 3
N_SHUFFLE = 1
MIN_TRAIN = 300
MIN_TEST = 60
MAX_TRAIN = 4000        # cap on training rows per fold (bounds fit time; still >3y of daily bars)

# 2026-12-01: FOREX and BOND were previously folded into neighbours -- FX vanished
# into "OTHER" when its volume column was zero for every bar, and every bond ETF
# was classified as plain ETF because the ticker happens to live in the ETF cache.
# Both are now first-class classes and are never pooled in the summary.
BOND_NAMES = {"TLT", "IEF", "SHY", "AGG", "BND", "TIP", "LQD", "HYG", "JNK"}

ETF_NAMES = {"SPY", "QQQ", "DIA", "IWM", "EEM", "EFA", "GLD", "SLV", "USO", "XLE", "DBC"}

# Every class the run is expected to cover. A class that produces zero cells is a
# coverage hole (wrong path, unreadable cache, all-NaN features), and the run says
# so instead of quietly reporting a smaller matrix.
EXPECTED_CLASSES = ("CRYPTO", "STOCKS", "ETF", "BOND", "FOREX", "FUTURES", "OTHER")


def classify(name: str, kind: str) -> str:
    if kind == "intraday":
        base = name[:-len("_1h.csv")]
        if base.endswith("USDT"):
            return "CRYPTO"
        # 2026-12-01: intraday FX files are EURUSD_X_1h.csv, i.e. base "EURUSD_X" --
        # no trailing underscore. The old `"_X_" in base` test therefore never matched,
        # so all 8 intraday FX series were classified STOCKS and polluted that class
        # in the 512-cell run. Test the suffix, matching the daily branch.
        if base.endswith("_X"):
            return "FOREX"
        if base.endswith("_F"):
            return "FUTURES"
        if base.upper() in BOND_NAMES:
            return "BOND"
        return "ETF" if base in ETF_NAMES else "STOCKS"
    if kind == "stock":
        return "STOCKS"
    if kind == "etf":
        base = name[:-len("_1d.csv")]
        # A bond ETF is an ETF by construction; the split exists because pooling a
        # duration instrument with an equity index measures neither of them.
        return "BOND" if base.upper() in BOND_NAMES else "ETF"
    if kind == "panel":
        base = name[:-len("_1d.csv")]
        if base.endswith("-USD"):
            return "CRYPTO"
        # longpanel names are AUDUSD_X / CL_F (no trailing underscore), so match the suffix
        if base.endswith("_X"):
            return "FOREX"
        if base.endswith("_F"):
            return "FUTURES"
        return "OTHER"
    return "OTHER"


def read_ohlcv(path: Path) -> pd.DataFrame | None:
    try:
        df = pd.read_csv(path)
    except Exception:
        return None
    cols = {c.lower(): c for c in df.columns}
    need = ["date", "open", "high", "low", "close", "volume"]
    if not all(k in cols for k in need):
        return None
    df = df.rename(columns={cols[k]: k for k in need})
    df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")
    for c in ("open", "high", "low", "close", "volume"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = (df.dropna(subset=["date", "close"])
            .drop_duplicates("date")
            .set_index("date")
            .sort_index())
    df = df[(df["close"] > 0)]
    return df if len(df) > MIN_TRAIN else None


def resample_4h(df: pd.DataFrame) -> pd.DataFrame:
    out = df.resample("4h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return out.dropna(subset=["close"])


def features(df: pd.DataFrame) -> pd.DataFrame:
    """Causal features on bar t only. No forward information anywhere."""
    c = df["close"]
    r1 = np.log(c).diff()
    f = pd.DataFrame(index=df.index)
    for lag in (1, 3, 5, 10, 20):
        f[f"ret{lag}"] = np.log(c).diff(lag)
    f["vol10"] = r1.rolling(10).std()
    f["vol20"] = r1.rolling(20).std()
    f["vol_ratio"] = f["vol10"] / f["vol20"]
    f["range"] = (df["high"] - df["low"]) / c
    f["body"] = (df["close"] - df["open"]) / c
    v = df["volume"].astype(float)
    f["vol_z"] = (v - v.rolling(20).mean()) / v.rolling(20).std()
    f["log_dollar_vol"] = np.log1p((v * c).clip(lower=0))
    # FX series in longpanel carry volume == 0 for every bar, which made vol_z all-NaN and
    # silently dropped every FOREX cell from the 512-cell run (found 2026-11-30). Neutralise
    # the volume features instead of losing the series.
    if not v.fillna(0).abs().any():
        f["vol_z"] = 0.0
        f["log_dollar_vol"] = 0.0
    f["zscore20"] = (c - c.rolling(20).mean()) / c.rolling(20).std()
    f["dist_ma20"] = c / c.rolling(20).mean() - 1.0
    f["dist_ma50"] = c / c.rolling(50).mean() - 1.0
    f["dow"] = df.index.dayofweek.astype(float)
    f["hour"] = df.index.hour.astype(float)
    return f.replace([np.inf, -np.inf], np.nan)


def run_cell(df: pd.DataFrame, h: int) -> dict | None:
    X = features(df)
    fwd = np.log(df["close"].shift(-h) / df["close"])
    y = (fwd > 0).astype(float)
    y[fwd.isna()] = np.nan
    data = X.copy()
    data["y"] = y
    data = data.dropna()
    n = len(data)
    if n < MIN_TRAIN + MIN_TEST * FOLDS:
        return None
    Xv = data.drop(columns=["y"]).to_numpy(dtype=float)
    yv = data["y"].to_numpy(dtype=float)

    # 3 contiguous test blocks over the last 45% of the sample
    blocks = [(0.55, 0.70), (0.70, 0.85), (0.85, 1.00)]
    preds, trues, nullpreds = [], [], []
    fold_auc, null_fold_auc = [], []
    for lo, hi in blocks:
        te0, te1 = int(n * lo), int(n * hi)
        tr_end = te0 - h                       # purge gap = horizon
        if tr_end < MIN_TRAIN or te1 - te0 < MIN_TEST:
            return None
        Xtr, ytr = Xv[max(0, tr_end - MAX_TRAIN):tr_end], yv[max(0, tr_end - MAX_TRAIN):tr_end]
        Xte, yte = Xv[te0:te1], yv[te0:te1]
        if len(np.unique(ytr)) < 2 or len(np.unique(yte)) < 2:
            return None
        model = HistGradientBoostingClassifier(
            max_iter=60, max_depth=3, learning_rate=0.08,
            min_samples_leaf=40, random_state=SEED)
        model.fit(Xtr, ytr)
        p = model.predict_proba(Xte)[:, 1]
        preds.append(p)
        trues.append(yte)
        fold_auc.append(float(roc_auc_score(yte, p)))
        # shuffled-label null: same pipeline, permuted training labels
        rng = np.random.default_rng(SEED + 7 * h)
        ysh = rng.permutation(ytr)
        mnull = HistGradientBoostingClassifier(
            max_iter=60, max_depth=3, learning_rate=0.08,
            min_samples_leaf=40, random_state=SEED)
        mnull.fit(Xtr, ysh)
        pn = mnull.predict_proba(Xte)[:, 1]
        nullpreds.append(pn)
        null_fold_auc.append(float(roc_auc_score(yte, pn)))

    P = np.concatenate(preds)
    T = np.concatenate(trues)
    PN = np.concatenate(nullpreds)
    auc = float(roc_auc_score(T, P))
    null_auc = float(roc_auc_score(T, PN))
    base = float(T.mean())
    acc = float(((P > 0.5) == (T > 0.5)).mean())
    majority = float(max(base, 1 - base))
    return {
        "n": int(n), "n_test": int(len(T)),
        "auc": round(auc, 4), "null_auc": round(null_auc, 4),
        "auc_minus_null": round(auc - null_auc, 4),
        "base_rate": round(base, 4),
        "acc": round(acc, 4), "majority_acc": round(majority, 4),
        "acc_minus_majority": round(acc - majority, 4),
        "fold_auc": [round(a, 4) for a in fold_auc],
        "fold_null_auc": [round(a, 4) for a in null_fold_auc],
        "folds_above_050": int(sum(a > 0.50 for a in fold_auc)),
        "gate": bool(auc >= 0.55 and (auc - null_auc) >= 0.02
                     and sum(a > 0.50 for a in fold_auc) >= 2
                     and len(T) >= 500),
    }


def collect_tasks() -> list[tuple[str, str, str, str, int]]:
    """(symbol, asset_class, path, bar_kind, horizon) for every cell to evaluate."""
    out = []
    for f in sorted(INTRA.glob("*_1h.csv")):
        for h in HORIZONS_HOURLY:
            out.append((f.stem[:-len("_1h")], classify(f.name, "intraday"), str(f), "1h", h))
    for kind, d in (("stock", STOCK), ("etf", ETF), ("panel", PANEL)):
        for f in sorted(d.glob("*_1d.csv")):
            for h in HORIZONS_DAILY:
                out.append((f.stem[:-len("_1d")], classify(f.name, kind), str(f), "1d", h))
    return out


def run_task(task: tuple[str, str, str, str, int]) -> dict | None:
    sym, cls, path, kind, h = task
    df = read_ohlcv(Path(path))
    if df is None:
        return None
    base_df = resample_4h(df) if (kind == "1h" and h == 4) else df
    cell = run_cell(base_df, h)
    if cell is None:
        return None
    cell.update({"symbol": sym, "asset_class": cls, "bar": kind, "horizon_bars": h,
                 # Keep the source path so downstream cost/robustness tools can
                 # re-read the exact series a verdict was reached on.
                 "path": path,
                 "horizon_label": (f"{h * 4}h" if (kind == "1h" and h == 4)
                                   else f"{h}{'h' if kind == '1h' else 'd'}")})
    return cell


def _markdown(payload: dict, res, per_class, by_class, missing: list[str], run_tag: str) -> str:
    """Render the per-class view. FOREX and BOND are separate rows, never pooled."""
    lines = [
        f"# Predictability matrix -- {run_tag}",
        "",
        f"Pre-registration: `{payload['prereg']}` (sealed before the first run, unchanged).",
        f"Generated: {payload['generated_utc']}",
        "",
        "```",
        f"cells tried        : {payload['n_trials']}",
        f"series             : {payload['n_series']}",
        f"cells passing gate : {payload['n_cells_passing']}",
        f"gate               : {payload['gate']}",
        "```",
        "",
        "## Per class (each class alone)",
        "",
        "| class | cells | series | mean AUC | max AUC | mean lift vs null | cells passing |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in per_class.sort_values("cells", ascending=False).itertuples(index=False):
        lines.append(f"| {r.asset_class} | {r.cells} | {r.series} | {r.auc_mean:.4f} | "
                     f"{r.auc_max:.4f} | {r.lift_null_mean:+.4f} | {r.n_pass} |")
    lines += ["", "## Per class x bar x horizon", "",
              "| class | bar | h | cells | mean AUC | mean lift | cells passing |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for r in by_class.sort_values(["asset_class", "bar", "horizon_bars"]).itertuples(index=False):
        lines.append(f"| {r.asset_class} | {r.bar} | {r.horizon_bars} | {r.cells} | "
                     f"{r.auc_mean:.4f} | {r.lift_null_mean:+.4f} | {r.n_pass} |")
    if missing:
        lines += ["", "## Coverage holes", "",
                  "These classes produced **zero** cells. That is a data/plumbing "
                  "result, not a null result -- they were not tested:", ""]
        lines += [f"- {c}" for c in missing]
    passing = payload["passing"]
    lines += ["", "## Cells that cleared the gate", ""]
    if not passing:
        lines.append("_None._")
    else:
        lines += ["| class | symbol | bar | h | AUC | null AUC | acc | majority | n_test |",
                  "|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for c in passing:
            lines.append(f"| {c['asset_class']} | {c['symbol']} | {c['bar']} | "
                         f"{c['horizon_bars']} | {c['auc']} | {c['null_auc']} | "
                         f"{c['acc']} | {c['majority_acc']} | {c['n_test']} |")
    lines += ["", "## Reading this", "",
              "A single cell passing is not an edge: with this many trials a few "
              "passes are expected from noise alone, so any survivor has to clear a "
              "multiplicity correction (Bonferroni over `n_trials`) before it counts. "
              "The honest comparison is AUC against the shuffled-label null in the "
              "same cell -- not against 0.5.", ""]
    return "\n".join(lines) + "\n"


def main() -> int:
    from concurrent.futures import ProcessPoolExecutor

    tasks = collect_tasks()
    workers = int(os.environ.get("PRED_WORKERS", max(1, min(10, (os.cpu_count() or 2)))))
    print(f"tasks: {len(tasks)} cells | workers: {workers}", file=sys.stderr)
    results = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, cell in enumerate(ex.map(run_task, tasks, chunksize=4), 1):
            if cell is not None:
                results.append(cell)
            if i % 40 == 0:
                print(f"  {i}/{len(tasks)} cells ({len(results)} usable)", file=sys.stderr)

    if not results:
        print("no cells produced", file=sys.stderr)
        return 1
    res = pd.DataFrame(results)
    n_trials = len(res)
    passed = res[res["gate"]].sort_values("auc", ascending=False)

    by_class = (res.groupby(["asset_class", "bar", "horizon_bars"])
                   .agg(cells=("auc", "size"), auc_mean=("auc", "mean"),
                        auc_p95=("auc", lambda s: float(np.percentile(s, 95))),
                        lift_null_mean=("auc_minus_null", "mean"),
                        n_pass=("gate", "sum"))
                   .reset_index())
    for c in ("auc_mean", "auc_p95", "lift_null_mean"):
        by_class[c] = by_class[c].round(4)

    # Per-class rollup with each class standing alone. The whole point of the
    # FOREX/BOND split is that a pooled "OTHER" row can hide a class that has no
    # cells at all, which reads as "tested and flat" when it was never tested.
    per_class = (res.groupby("asset_class")
                    .agg(cells=("auc", "size"), series=("symbol", "nunique"),
                         auc_mean=("auc", "mean"), auc_max=("auc", "max"),
                         lift_null_mean=("auc_minus_null", "mean"),
                         n_pass=("gate", "sum"))
                    .reset_index())
    for c in ("auc_mean", "auc_max", "lift_null_mean"):
        per_class[c] = per_class[c].round(4)
    present = set(per_class["asset_class"])
    missing = [c for c in EXPECTED_CLASSES if c not in present]

    run_tag = os.environ.get("PRED_RUN_TAG", "2026-12-01")
    payload = {
        "task": "PREDICTABILITY_MATRIX",
        "prereg": "research/prereg_predictability_matrix_2026-11-30.md",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "run_tag": run_tag,
        "n_trials": n_trials,
        "n_series": len({(c["symbol"], c["bar"]) for c in results}),
        "gate": "pooled AUC>=0.55, AUC-null>=0.02, >0.50 in >=2/3 folds, n_test>=500",
        "n_cells_passing": int(len(passed)),
        "classes_covered": sorted(present),
        "classes_with_zero_cells": missing,
        "passing": passed.to_dict(orient="records"),
        "by_class_summary": by_class.to_dict(orient="records"),
        "per_class_summary": per_class.to_dict(orient="records"),
        "top20_by_auc": res.sort_values("auc", ascending=False).head(20).to_dict(orient="records"),
        "cell_counts": {"total": n_trials},
        "cells": res.to_dict(orient="records"),
    }
    out_json = OUT / f"PREDICTABILITY_MATRIX_{run_tag}.json"
    out_md = OUT / f"PREDICTABILITY_MATRIX_{run_tag}.md"
    out_json.write_text(json.dumps(payload, indent=1, default=str))
    out_md.write_text(_markdown(payload, res, per_class, by_class, missing, run_tag))
    print(f"cells: {n_trials} | passing: {len(passed)} | wrote {out_json.name}, {out_md.name}",
          file=sys.stderr)
    if missing:
        print(f"::warning::classes with ZERO cells this run: {', '.join(missing)}", file=sys.stderr)
    if len(passed):
        print(passed[["asset_class", "symbol", "bar", "horizon_bars", "auc",
                      "null_auc", "acc", "majority_acc", "n_test"]].to_string(index=False),
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
