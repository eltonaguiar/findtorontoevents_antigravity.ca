# GHA Tier-3 fixes (claude-gainer bootstrap/persistence, futures sweep guard, strategy-exploration budget) — 2026-12-09

## What was broken

From latest-state re-checks (BrowserOS sweep of all 417 workflow files'
latest Scheduled/main runs + downloaded latest-run log zips):

- `claude-gainer-tracker` #1438 Scheduled FAILURE: scanner NO-OP
  (`no_models`) → self-improver retrain impossible ("No training data
  available at all", feature_matrix.csv + online_training_data.csv +
  pick history all absent) → Step 9 hard-fails the job. Root cause:
  `claude_gainer_ml/models/*.joblib`, `tracker/*` (except 2 files) and
  `data/` are gitignored (`.gitignore:387,445,452,511`), so the
  workflow's own `git add … || true` commit steps silently committed
  nothing — weekly retrains evaporated (training_meta: 197 days
  untrained) and every fresh runner starts model-less forever.
- `tools/futures_param_sweep.py:236`: `min()`/`max()` over
  `best['trades']` with no empty guard. When Binance 451s block all
  data (n=0 every variant), the sweep crashed `ValueError: min() arg
  is an empty sequence` after writing its JSON.
- `strategy-exploration.yml`: final hub push exhausted
  `MAX_TOTAL_SECONDS=480` (run 48301777551: "All 4 index-only push
  attempts failed") on a storm-commit main, failing a gate-completed
  run at the last step.

Already fixed on main (verified, intentionally not duplicated):
`dna-mutation-cycle` null-`pnl_pct` guard (`74ae95e56d2`);
`ml-battleground-retrain` Python 3.12 setup (scheduled #202 predates
the fix commit; dispatch runs on 3.12 green after it).

## What changed

- `claude-gainer-tracker.yml`:
  - New "Step 0b" bootstrap in `predict-and-track`: when no
    `models/*.joblib` exists, run `train_model.py` (Binance klines,
    unconditional save) before the scanner. Step cap 20m; job
    timeout 30→45m to absorb bootstrap on first runs.
  - Both commit steps (predict Step 6, weekly-retrain) now use
    `git add -f` for models/tracker-history/training CSVs so trained
    artifacts actually persist past `.gitignore`.
- `tools/futures_param_sweep.py`: no change in this PR — the same
  empty-trades guard already landed on main independently
  (`"n/a (no trades)"`); cherry-pick conflict resolved in favor of main.
- `strategy-exploration.yml`: no change in this PR — the same
  `MAX_TOTAL_SECONDS` 480→900 index-only fix already landed on main
  independently (cycle 94, run 48286478196 analysis); cherry-pick
  conflict resolved in favor of main.

## Verification

- YAML parse: 3 edited workflows OK; `py_compile` on
  `tools/futures_param_sweep.py` OK.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py tests/test_schedule_guard_invariant.py -q -p no:seleniumbase` → 60 passed.
- Re-run proof: dispatch `claude-gainer-tracker` and
  `strategy-exploration` from this branch (`workflow_dispatch`) and
  monitor to green — see PR description.
