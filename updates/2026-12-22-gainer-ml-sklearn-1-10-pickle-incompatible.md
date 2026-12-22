# 2026-12-22 — Claude Gainer ML scanner fails to unpickle its committed RandomForest under scikit-learn 1.10.0

## What was broken

Two workflows install `claude_gainer_ml/requirements.txt` and then load the committed model
`claude_gainer_ml/models/claude_rf.joblib`:

- `.github/workflows/claude-gainer-tracker.yml` (`predict-and-track` job)
- `.github/workflows/claude-gainer-ml-live.yml` (`scan` job)

Both failed on 2026-12-22 with the same traceback:

```
  File ".../claude_gainer_ml/live_scanner.py", line 188, in load_models
    rf = joblib.load(rf_path)
  ...
  File "sklearn/tree/_tree.pyx", line 821, in sklearn.tree._tree.Tree.__cinit__
TypeError: __cinit__() takes exactly 4 positional arguments (3 given)
```

Observed failures:

| Workflow | Run | Time | Runner Python | Installed scikit-learn | Result |
|---|---|---|---|---|---|
| claude-gainer-tracker | 50970081482 (#1535) | 04:13Z | 3.12 | 1.10.0 | failure |
| claude-gainer-ml-live | 50972106060 (#7716) | 04:27Z | 3.12 | 1.10.0 | failure |
| claude-gainer-tracker | 50935304168 (#1534) | 00:28Z | 3.11 | 1.9.1 | success |
| claude-gainer-ml-live | 50954256499 (#7715) | 02:28Z | 3.11 | 1.9.1 | success |

## Cause

`claude_gainer_ml/requirements.txt` listed `scikit-learn>=1.9.1` with no upper bound.
scikit-learn 1.10.0 was released and **requires Python >= 3.12** (1.9.1 requires >= 3.11).
The workflows' `python-version: '3.12'` (set by PR #2559) therefore installs 1.10.0, while the
committed `claude_rf.joblib` was pickled under scikit-learn 1.9.1 on 2026-12-09
(`claude_gainer_ml/models/training_meta.json`: `"trained_at": "2026-12-09T15:10:10.982788+00:00"`,
`"model_version": "3.1.0"`). 1.10.0 changed `sklearn.tree._tree.Tree.__cinit__` from 3 to 4
positional arguments, so the old pickle cannot be unpickled.

The workflow's `Step 0b: Bootstrap model if none present` only retrains when no `models/*.joblib`
exists, so the stale pickle is reused every run (`Models present - skipping bootstrap`).

## What changed

`claude_gainer_ml/requirements.txt`:

```diff
-scikit-learn>=1.9.1
+scikit-learn==1.9.1
```

with a short comment naming the reason and the failing run. This is the version the committed
model was pickled with and it has `cp311` and `cp312` wheels, so both workflows (Python 3.11 or
3.12) install it.

## Reproduction and verification

Reproduced the exact failure and the fix locally with `uv`:

- `uv run --python 3.12 --with scikit-learn==1.10.0 ... joblib.load(claude_rf.joblib)` →
  `TypeError: __cinit__() takes exactly 4 positional arguments (3 given)` (same traceback).
- `uv run --python 3.12 --with scikit-learn==1.9.1 ... joblib.load(claude_rf.joblib)` →
  `loaded OK: CalibratedClassifierCV`.
- `claude_xgb.joblib` and `claude_scaler.joblib` load fine under xgboost 3.2.0 and 3.5.0 and
  scikit-learn 1.9.1 (no change needed).
- `uv pip compile claude_gainer_ml/requirements.txt --python-version 3.11` → `scikit-learn==1.9.1`,
  `scipy==1.17.1`, exit 0.
- `uv pip compile claude_gainer_ml/requirements.txt --python-version 3.12` → `scikit-learn==1.9.1`,
  `scipy==1.18.1`, exit 0.

Not yet verified: a scheduled run of the two workflows on this commit (the next `claude-gainer-tracker`
run is at ~08:15Z; `claude-gainer-ml-live` runs every 2 h).

PyPI metadata confirming the version split: `scikit-learn 1.9.1 requires_python >=3.11` (6 cp311 + 6 cp312 wheels),
`scikit-learn 1.10.0 requires_python >=3.12` (0 cp311 + 6 cp312 wheels).
