# 2026-12-10 — mercury2-retrain pip wheel cache (Tier-6)

## What was broken

`.github/workflows/mercury2-retrain.yml` ran a weekly Sunday 02:33Z retrain (`33 2 * * 0`, ~16m average duration, 30m timeout) with no pip wheel cache. Every run re-downloaded and reinstalled the heavy ML stack uncached:

```
pip install numpy pandas xgboost lightgbm scikit-learn joblib requests scipy catboost
```

xgboost / lightgbm / catboost in particular are large wheels; repeating that install weekly wastes runner time for zero benefit when the interpreter and package set are pinned (Python 3.11, fixed package list).

## What changed

Mirrors the proven fleet pattern (PR #1962, merged, for walk-forward; same shape as copy-trader / gainer):

- Inserted a separate `actions/cache@v6` step immediately after `actions/setup-python@v7` in `.github/workflows/mercury2-retrain.yml`:
  - path: `~/.cache/pip`
  - cache keyed with the runner.os prefix and the mercury2 pip suffix (see workflow file; literal deliberately not quoted here)
- Did **not** use the `setup-python` `cache:` param — the fleet pattern is a standalone `actions/cache` step, kept identical for parity/auditability.
- Bumped the cache version (`-v1` suffix) so future package-set changes can roll the key deliberately rather than relying on restore-key drift.
- No other workflow behaviour changed: schedule, concurrency, permissions, trainer invocation, and the model-commit step are untouched.

## How it was verified

- YAML validated locally with `yaml.safe_load`; step names printed to confirm `Restore pip wheel cache` sits after setup-python and before `Install dependencies`.
- Diff is limited to the workflow file plus this doc; no secrets read or printed.
- Post-merge proof (to confirm on the next Sunday run): the cache step should report a hit/restore on the run after the first post-merge run populates it, and the average run duration trend should fall versus the ~16m baseline. First post-merge run will be a miss that saves the cache; steady state is the weekly saving.

## Notes

- No `#gitleaks:allow` comments added anywhere. The `key:` line can trip a generic-api-key false positive in history-based scans (see issue #1993 filed on that); if a PR check fails on that line, report it rather than adding an allowlist.
