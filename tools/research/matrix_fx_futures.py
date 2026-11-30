#!/usr/bin/env python3
"""FOREX + FUTURES extension of the predictability matrix.

Protocol: research/prereg_matrix_fx_futures_2026-11-30.md (sealed before this run).
Reuses run_cell/read_ohlcv/classify from predictability_matrix.py so the estimator is identical
to the 512-cell run - the only change is which series are fed in.
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
sys.path.insert(0, "tools/research")
import predictability_matrix as pm

OUT = Path("research/PREDICTABILITY_MATRIX_FX_FUTURES_2026-11-30.json")
CLASSES = {"FOREX", "FUTURES"}


def tasks():
    out = []
    for f in sorted(pm.PANEL.glob("*_1d.csv")):
        cls = pm.classify(f.name, "panel")
        if cls not in CLASSES:
            continue
        for h in pm.HORIZONS_DAILY:
            out.append((f.stem[:-3], cls, str(f), "1d", h))
    return out


def main():
    t = tasks()
    print(f"tasks: {len(t)} cells over {len({x[0] for x in t})} series", file=sys.stderr)
    workers = int(os.environ.get("PRED_WORKERS", max(1, min(8, os.cpu_count() or 2))))
    results = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, cell in enumerate(ex.map(pm.run_task, t, chunksize=2), 1):
            if cell is not None:
                results.append(cell)
            if i % 30 == 0:
                print(f"  {i}/{len(t)} ({len(results)} usable)", file=sys.stderr)
    if not results:
        print("no usable cells", file=sys.stderr)
        return 1
    res = pd.DataFrame(results)
    passed = res[res["gate"]].sort_values("auc", ascending=False)
    by_class = (res.groupby(["asset_class", "horizon_bars"])
                   .agg(cells=("auc", "size"), auc_mean=("auc", "mean"),
                        auc_max=("auc", "max"),
                        lift_null_mean=("auc_minus_null", "mean"),
                        n_pass=("gate", "sum")).reset_index())
    for c in ("auc_mean", "auc_max", "lift_null_mean"):
        by_class[c] = by_class[c].round(4)
    payload = {
        "task": "PREDICTABILITY_MATRIX_FX_FUTURES",
        "prereg": "research/prereg_matrix_fx_futures_2026-11-30.md",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "n_trials": int(len(res)),
        "n_series": len({(c["symbol"], c["bar"]) for c in results}),
        "gate": "pooled AUC>=0.55, AUC-null>=0.02, >0.50 in >=2/3 folds, n_test>=500",
        "bonferroni_alpha": 0.05 / max(1, len(res)),
        "n_cells_passing": int(len(passed)),
        "passing": passed.to_dict(orient="records"),
        "by_class_summary": by_class.to_dict(orient="records"),
        "top10_by_auc": res.sort_values("auc", ascending=False).head(10).to_dict(orient="records"),
        "cells": res.to_dict(orient="records"),
    }
    OUT.write_text(json.dumps(payload, indent=1, default=str))
    print(f"cells: {len(res)} | passing: {len(passed)} | wrote {OUT}", file=sys.stderr)
    for c in payload["by_class_summary"]:
        print(c, file=sys.stderr)
    if len(passed):
        print(passed[["asset_class", "symbol", "horizon_label", "auc", "null_auc",
                      "acc", "majority_acc", "n_test"]].to_string(index=False), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
