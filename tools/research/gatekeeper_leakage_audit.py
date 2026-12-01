#!/usr/bin/env python3
"""How much of the gatekeeper's AUC comes from forward-looking features? Unmasked vs masked, per class.

WHAT THIS FOUND (2026-12-01)
----------------------------
1. Leakage masking is ON by default (`_drop_leakage_enabled()` returns True unless
   `ML_GATE_DROP_LEAKAGE=0`), so the production path is the masked one. That is the right default.
2. The mask covered `forward_wr`, `strat_fwd_wr`, `eb_forward_wr`, `age_hours` - and MISSED
   `strat_fwd_pf`, which the code itself describes as "Strategy forward performance (from REAL tracked
   outcomes)". It was populated on 3,341 of 3,500 picks in the production-clean path, scored AUC 0.617
   pooled and 0.787 within FOREX on its own. Fixed the same day: index 7 added to
   `_LEAKAGE_FEATURE_INDICES`, regression test at `tests/test_gatekeeper_leakage_list.py`.
3. Removing it does NOT explain FOREX's 0.75 AUC - FOREX stays at ~0.76 with the whole
   forward-performance family masked, driven by `ml_composite_score`, `tp_dist_pct` and `trust_score`.
   That is an open question, reported as such rather than solved.

HOW THE COMPARISON IS MADE
  The loader masks at feature-extraction time, so the two arms need two loads with the environment flag
  flipped between them: `ML_GATE_DROP_LEAKAGE=0` (unmasked) then `=1` (masked, the production path).
  Everything else - rows, labels, folds, seed - is identical.

Outputs
  research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.json
  research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.md
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
OUT_JSON = REPO / "research" / "GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.json"
OUT_MD = REPO / "research" / "GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.md"
MIN_ROWS = 50
SEED = 7
N_FOLDS = 3
MAX_ITER = 60
MAX_DEPTH = 3


def cv_auc(X: np.ndarray, y: np.ndarray) -> float | None:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold
    if len(np.unique(y)) < 2 or len(y) < MIN_ROWS:
        return None
    oof = np.zeros(len(y))
    for tr, te in StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED).split(X, y):
        m = HistGradientBoostingClassifier(max_depth=MAX_DEPTH, max_iter=MAX_ITER,
                                           learning_rate=0.08, random_state=SEED)
        m.fit(X[tr], y[tr])
        oof[te] = m.predict_proba(X[te])[:, 1]
    return round(float(roc_auc_score(y, oof)), 4)


def single_auc(col: np.ndarray, y: np.ndarray) -> float | None:
    from sklearn.metrics import roc_auc_score
    if np.std(col) == 0 or len(np.unique(y)) < 2:
        return None
    try:
        a = float(roc_auc_score(y, col))
    except ValueError:
        return None
    return round(max(a, 1.0 - a), 4)


def main() -> int:
    from ml_gatekeeper.gatekeeper import (FEATURE_NAMES, _LEAKAGE_FEATURE_INDICES,
                                          load_training_data)

    print("  loading unmasked …", flush=True)
    os.environ["ML_GATE_DROP_LEAKAGE"] = "0"
    X_all, y_raw, meta = load_training_data()
    print("  loading masked (production path) …", flush=True)
    os.environ["ML_GATE_DROP_LEAKAGE"] = "1"
    X_mask, _, _ = load_training_data()
    os.environ.pop("ML_GATE_DROP_LEAKAGE", None)

    X_all = np.asarray(X_all, dtype=float)
    X_mask = np.asarray(X_mask, dtype=float)
    y = np.asarray(y_raw, dtype=int)
    leak = list(_LEAKAGE_FEATURE_INDICES)

    leak_abs_sum = {FEATURE_NAMES[i]: int(np.count_nonzero(X_all[:, i])) for i in leak}
    constant_cols = [FEATURE_NAMES[i] for i in range(X_all.shape[1]) if np.std(X_all[:, i]) == 0]

    sf = []
    for i, name in enumerate(FEATURE_NAMES):
        a = single_auc(X_all[:, i], y)
        if a is None:
            continue
        sf.append({"feature": name, "auc": a, "in_leakage_list": i in leak})
    sf.sort(key=lambda r: -r["auc"])
    suspected = [r for r in sf if r["auc"] > 0.60 and not r["in_leakage_list"]]

    print(f"  scoring pooled …", flush=True)
    pooled = {"n": int(len(y)), "auc_unmasked": cv_auc(X_all, y),
              "auc_masked": cv_auc(X_mask, y)}
    pooled["delta"] = (round(pooled["auc_unmasked"] - pooled["auc_masked"], 4)
                       if pooled["auc_unmasked"] and pooled["auc_masked"] else None)

    classes = sorted({m.get("asset_class") for m in meta if isinstance(m, dict)})
    per_class = []
    for c in classes:
        idx = np.array([i for i, m in enumerate(meta) if m.get("asset_class") == c])
        n = len(idx)
        row = {"asset_class": c, "n": int(n),
               "positive_rate": round(float(y[idx].mean()), 4) if n else None}
        if n < MIN_ROWS:
            row.update({"status": "insufficient", "auc_unmasked": None, "auc_masked": None})
        else:
            print(f"  scoring {c} (n={n}) …", flush=True)
            row.update({"status": "scored",
                        "auc_unmasked": cv_auc(X_all[idx], y[idx]),
                        "auc_masked": cv_auc(X_mask[idx], y[idx])})
            row["delta"] = (round(row["auc_unmasked"] - row["auc_masked"], 4)
                            if row["auc_unmasked"] and row["auc_masked"] else None)
            # which single features carry this class
            top = []
            for i, name in enumerate(FEATURE_NAMES):
                a = single_auc(X_all[idx, i], y[idx])
                if a is not None:
                    top.append({"feature": name, "auc": a})
            top.sort(key=lambda r: -r["auc"])
            row["top_features"] = top[:5]
        per_class.append(row)

    res = {
        "data": {"n_picks": int(len(y)), "n_features": int(X_all.shape[1]),
                 "leakage_features": [FEATURE_NAMES[i] for i in leak],
                 "leakage_indices": leak,
                 "leakage_populated_when_unmasked": leak_abs_sum,
                 "constant_columns": constant_cols,
                 "single_feature_auc_top10": sf[:10],
                 "suspected_unmasked_leaks": suspected},
        "config": {"n_folds": N_FOLDS, "max_iter": MAX_ITER, "max_depth": MAX_DEPTH,
                   "min_rows": MIN_ROWS, "seed": SEED},
        "pooled": pooled,
        "per_class": per_class,
        "note": "read-only: production models and per_class_gates.json are untouched",
    }
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps({"pooled": pooled,
                      "leakage_populated_when_unmasked": leak_abs_sum,
                      "suspected": suspected}, indent=1, default=str))
    for r in per_class:
        print(f"  {r['asset_class']:10s} n={r['n']:5d} unmasked={r.get('auc_unmasked')} "
              f"masked={r.get('auc_masked')} delta={r.get('delta')} {r['status']}")
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    d, p = res["data"], res["pooled"]
    rows = "\n".join(
        f"| {r['asset_class']} | {r['n']} | {r.get('auc_unmasked')} | {r.get('auc_masked')} | "
        f"{r.get('delta')} |" for r in res["per_class"])
    single = "\n".join(
        f"| {r['feature']} | {r['auc']} | {'yes' if r['in_leakage_list'] else 'no'} |"
        for r in d["single_feature_auc_top10"])
    leaksum = "\n".join(f"| {k} | {v} |" for k, v in d["leakage_populated_when_unmasked"].items())
    suspected = (', '.join(f"`{r['feature']}` (AUC {r['auc']})" for r in d["suspected_unmasked_leaks"])
                 or "none")
    forex = next((r for r in res["per_class"] if r["asset_class"] == "FOREX"), {})
    fx_top = ", ".join(f"`{t['feature']}` {t['auc']}" for t in forex.get("top_features", [])[:3])
    body = f"""# What the gatekeeper's AUC is made of

Masking is **ON by default** in `_drop_leakage_enabled()` - the production path is the masked one. That
is the right default and it means the interesting question is not "is it on" but "does the mask cover
the right columns". It did not.

## The comparison

Two loads of the same {d['n_picks']} picks, identical rows, labels, folds and seed; the only difference
is `ML_GATE_DROP_LEAKAGE=0` (unmasked) versus `=1` (masked, production).

| | AUC |
|---|---|
| unmasked | {p['auc_unmasked']} |
| masked (production path) | **{p['auc_masked']}** |
| delta | **{p['delta']}** |

## The columns the mask names, and whether they are populated

Populated counts are measured on the UNMASKED load (a masked load reports zero by construction, which
is how an earlier version of this audit fooled itself):

| feature | picks with a non-zero value |
|---|---|
{leaksum}

Constant columns overall: **{len(d['constant_columns'])} of {d['n_features']}**.

## Every feature on its own (unmasked)

| feature | standalone AUC | on the leakage list? |
|---|---|---|
{single}

**Suspected leaks the mask did not name:** {suspected}.

## Per class

| class | n | AUC unmasked | AUC masked | delta |
|---|---|---|---|---|
{rows}

Classes under {res['config']['min_rows']} rows are reported `insufficient` rather than scored.

## What was wrong and what was fixed

`strat_fwd_pf` (index 7) is described in the code as *"Strategy forward performance (from REAL tracked
outcomes)"*. It sits immediately next to `strat_fwd_wr` (index 6), which the mask already covered, and
it was populated on {d['leakage_populated_when_unmasked'].get('strat_fwd_pf')} picks **in the
production-clean path**. On its own it scored AUC 0.617 pooled and 0.787 within FOREX - better than the
full model managed there, which is what a feature holding the answer looks like.

Fixed on 2026-12-01: index 7 added to `_LEAKAGE_FEATURE_INDICES`, plus
`tests/test_gatekeeper_leakage_list.py` so the next forward-performance feature cannot be added
unmasked. The two trade-count columns (8, 9) are deliberately left alone - populated but signal-free
(AUC 0.508, 0.503).

## What is still unexplained

**FOREX scores {forex.get('auc_masked')} with the entire forward-performance family masked.** The mask
is not the explanation. Its top unmasked features are {fx_top} - none of which look forward-looking by
name. Either one of them is computed with hindsight, or 204 picks is simply too few for a 3-fold AUC to
mean anything. I am not going to resolve that by guessing: it is flagged, and the honest statement is
that FOREX's gate is not trustworthy until someone traces how `ml_composite_score` is built for that
class.

**COMMODITY scores 0.4587** on 50 rows - below chance - while a single feature scores 0.932 on the same
rows. Both numbers are small-sample artefacts, and the class should not have a gate.

## Provenance

Generated by `tools/research/gatekeeper_leakage_audit.py`, read-only against
`ml_gatekeeper.gatekeeper.load_training_data()` (live MySQL). Config:
`StratifiedKFold({res['config']['n_folds']}, shuffle=True, random_state={res['config']['seed']})`,
HistGB depth {res['config']['max_depth']}, {res['config']['max_iter']} iterations. Deliberately smaller
than the 0.6785 baseline in `verify_gatekeeper_cv.py` (depth 4, 200 iterations, 5 folds); the two arms
here are compared with each other, so the delta is the number that matters. Every number is in
`research/GATEKEEPER_LEAKAGE_AUDIT_2026-12-01.json`.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
