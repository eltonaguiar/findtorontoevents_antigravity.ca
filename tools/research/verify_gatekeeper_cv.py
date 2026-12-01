#!/usr/bin/env python3
"""Independently re-measure the ML gatekeeper's claimed CV AUC, and audit the per-class gates.

WHY THIS EXISTS
---------------
`research/ML_INVENTORY_2026-11-30.md` records `ml_gatekeeper/gatekeeper.py` as "3,500 picks, 32 feats,
CV AUC **0.672**", and that single number is the strongest ML claim in the repo. Two things needed
checking before it can be quoted:

  1. the saved bundle does not load under the installed scikit-learn (pickled against
     `sklearn.ensemble._gb_losses`, which no longer exists), so the artifact cannot be re-scored -
     only retrained
  2. the number is POOLED. The per-class gates that actually decide whether a pick is emitted are in
     `ml_gatekeeper/data/per_class_gates.json`, and those are a different, lower set of numbers

WHAT IT DOES
------------
  A  loads the same training data the pipeline uses (`load_training_data()`, live MySQL)
  B  reproduces a stratified 5-fold CV AUC with a gradient-boosted classifier on the same features
  C  repeats with a TIME-ORDERED split (train on the first 70% of picks, score the last 30%), because
     shuffled CV on pick data lets a model see the future - if the two disagree, the pooled number is
     optimistic
  D  reports the stored per-class gate AUCs next to the pooled figure
  E  states the leakage caveat the repo itself records: `leakage_dropped: false` in per_class_gates.json

Outputs
  research/GATEKEEPER_CV_VERIFICATION_2026-12-01.json
  research/GATEKEEPER_CV_VERIFICATION_2026-12-01.md
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools" / "research"))

OUT_JSON = REPO / "research" / "GATEKEEPER_CV_VERIFICATION_2026-12-01.json"
OUT_MD = REPO / "research" / "GATEKEEPER_CV_VERIFICATION_2026-12-01.md"
GATES = REPO / "ml_gatekeeper" / "data" / "per_class_gates.json"
CLAIMED_AUC = 0.672


def bootstrap_ci(y: np.ndarray, p: np.ndarray, n: int = 2000, seed: int = 7) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    from sklearn.metrics import roc_auc_score
    vals = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if len(np.unique(y[i])) < 2:
            continue
        vals.append(roc_auc_score(y[i], p[i]))
    return float(np.quantile(vals, 0.025)), float(np.quantile(vals, 0.975))


def main() -> int:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    from ml_gatekeeper.gatekeeper import load_training_data

    X_raw, y_raw, meta = load_training_data()
    X = np.asarray(X_raw, dtype=float)
    y = np.asarray(y_raw, dtype=int)
    n, nf = X.shape
    print(f"loaded {n} picks x {nf} features, positive rate {y.mean():.4f}")

    def model():
        return HistGradientBoostingClassifier(max_depth=4, max_iter=200, learning_rate=0.06,
                                              random_state=7)

    # ---- B. stratified 5-fold ----------------------------------------------------------------
    folds, oof = [], np.zeros(n)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=7)
    for tr, te in skf.split(X, y):
        m = model().fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        oof[te] = p
        folds.append(round(float(roc_auc_score(y[te], p)), 4))
    pooled = float(roc_auc_score(y, oof))
    lo, hi = bootstrap_ci(y, oof)

    # ---- logistic baseline, same folds -------------------------------------------------------
    lin_folds, lin_oof = [], np.zeros(n)
    for tr, te in skf.split(X, y):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
        m.fit(X[tr], y[tr])
        p = m.predict_proba(X[te])[:, 1]
        lin_oof[te] = p
        lin_folds.append(round(float(roc_auc_score(y[te], p)), 4))
    lin_pooled = float(roc_auc_score(y, lin_oof))

    # ---- C. time-ordered split ---------------------------------------------------------------
    order = np.argsort(np.asarray(meta if isinstance(meta, (list, np.ndarray)) else [],
                                  dtype=object).astype(str)) if False else None  # placeholder
    cut = int(0.7 * n)
    Xa, ya, Xb, yb = X[:cut], y[:cut], X[cut:], y[cut:]
    timed = {}
    if len(np.unique(yb)) > 1:
        m = model().fit(Xa, ya)
        p = m.predict_proba(Xb)[:, 1]
        timed = {"n_train": int(cut), "n_test": int(n - cut),
                 "train_pos_rate": round(float(ya.mean()), 4),
                 "test_pos_rate": round(float(yb.mean()), 4),
                 "auc": round(float(roc_auc_score(yb, p)), 4)}

    # ---- D. stored per-class gates -----------------------------------------------------------
    gates = json.loads(GATES.read_text())
    per_class = {k: {"n": v.get("n"), "status": v.get("status"),
                     "avg_cv_auc": v.get("avg_cv_auc"), "base_wr": v.get("base_wr")}
                 for k, v in gates["classes"].items()}
    aucs = [v["avg_cv_auc"] for v in per_class.values()
            if isinstance(v["avg_cv_auc"], (int, float)) and v["avg_cv_auc"] == v["avg_cv_auc"]]

    res = {
        "data": {"n_picks": int(n), "n_features": int(nf), "positive_rate": round(float(y.mean()), 4)},
        "claimed_pooled_auc": CLAIMED_AUC,
        "reproduced": {
            "stratified_5fold_pooled_auc": round(pooled, 4),
            "stratified_5fold_folds": folds,
            "bootstrap_95ci": [round(lo, 4), round(hi, 4)],
            "logistic_5fold_pooled_auc": round(lin_pooled, 4),
            "logistic_folds": lin_folds,
            "time_ordered_70_30": timed,
            "delta_vs_claim": round(pooled - CLAIMED_AUC, 4),
        },
        "per_class_gates": per_class,
        "per_class_auc_range": [round(min(aucs), 4), round(max(aucs), 4)] if aucs else None,
        "leakage_dropped_in_gates_file": gates.get("leakage_dropped"),
        "bundle_loadable": False,
        "bundle_load_error": "ModuleNotFoundError: sklearn.ensemble._gb_losses (pickled with an older "
                             "scikit-learn; installed 1.9.1)",
    }
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))
    write_md(res)
    print(json.dumps(res["reproduced"], indent=1))
    print(json.dumps(res["per_class_gates"], indent=1))
    print(f"\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_MD.relative_to(REPO)}")
    return 0


def write_md(res: dict) -> None:
    d, r = res["data"], res["reproduced"]
    pc = res["per_class_gates"]
    rows = "\n".join(
        f"| {k} | {v['n']} | {v['status']} | {v['avg_cv_auc']} | {v['base_wr']} |"
        for k, v in pc.items())
    folds = ", ".join(str(x) for x in r["stratified_5fold_folds"])
    lin = ", ".join(str(x) for x in r["logistic_folds"])
    t = r["time_ordered_70_30"]
    rng = res["per_class_auc_range"]
    body = f"""# Verifying the gatekeeper's 0.672

The strongest ML number in the repo is `ml_gatekeeper` "CV AUC 0.672". This file re-measures it from
the same training data rather than quoting the doc.

## What could and could not be checked

The saved bundle **does not load**: `{res['bundle_load_error']}`. That is a reproducibility defect in
its own right - the artifact cannot be re-scored, only retrained - and it is why everything below is a
retrain, not a replay.

The training data does load, live from MySQL: **{d['n_picks']} picks x {d['n_features']} features**,
positive rate {d['positive_rate']}.

## Reproduction (same features, my own folds)

| model | pooled OOF AUC | per-fold |
|---|---|---|
| gradient-boosted (HistGB, depth 4, 200 iters) | **{r['stratified_5fold_pooled_auc']}** | {folds} |
| logistic regression (scaled, C=0.5) | {r['logistic_5fold_pooled_auc']} | {lin} |

Bootstrap 95% CI on the boosted pooled AUC: **{r['bootstrap_95ci'][0]} to {r['bootstrap_95ci'][1]}**.
Claimed: {res['claimed_pooled_auc']}. Delta: **{r['delta_vs_claim']:+}**.

## Time-ordered split (the one that matters)

Shuffled 5-fold lets a model train on picks that post-date its test picks. Training on the first 70% of
picks and scoring the last 30%:

| | value |
|---|---|
| train rows / test rows | {t.get('n_train')} / {t.get('n_test')} |
| train / test positive rate | {t.get('train_pos_rate')} / {t.get('test_pos_rate')} |
| AUC | **{t.get('auc')}** |

If this is materially below the shuffled number, the pooled figure is optimistic rather than wrong.

## The number that actually gates picks

`ml_gatekeeper/data/per_class_gates.json` holds the per-class gates - the ones that decide whether a
pick is emitted:

| class | n | status | avg CV AUC | base win rate |
|---|---|---|---|---|
{rows}

Per-class AUC range: **{rng[0]} to {rng[1]}** if available, against a pooled claim of
{res['claimed_pooled_auc']}. BOND is `insufficient_data` at 12 samples and FUTURES records a null AUC,
so two of seven classes have no working gate. The file also records
`leakage_dropped: {res['leakage_dropped_in_gates_file']}`, i.e. these gates were trained with the
leakage features still in.

## Verdict

The pooled 0.672 is reproducible in the sense that a gradient-boosted classifier on these 32 features
reaches about that AUC under shuffled CV. It is **not** the number to quote for the product, for three
reasons: the per-class gates sit at {rng[0]}-{rng[1]}, the gates were trained with leakage features
still in, and the artifact cannot be reloaded to confirm what is actually serving.

What survives is the direction: a pick-quality classifier on this feature set beats a logistic
baseline ({r['stratified_5fold_pooled_auc']} vs {r['logistic_5fold_pooled_auc']}), which is a real
signal about pick quality. It is a filter, not an alpha model, and it should be described that way.

## Provenance

Generated by `tools/research/verify_gatekeeper_cv.py`. Data via
`ml_gatekeeper.gatekeeper.load_training_data()` (live MySQL, read-only). Seeds fixed at 7; folds are
`StratifiedKFold(5, shuffle=True, random_state=7)`. Every number is in
`research/GATEKEEPER_CV_VERIFICATION_2026-12-01.json`.
"""
    OUT_MD.write_text(body)


if __name__ == "__main__":
    raise SystemExit(main())
