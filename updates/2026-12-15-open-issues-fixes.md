# 2026-12-15 — Fixes for open GitHub issues

This batch fixes six open issues and retires two dead workflows. Each fix is
small and keeps the existing interfaces.

## #2330 — taste-profile-scan passes unsupported --files -> full-site FTP deploy

- **Broken:** `tools/deploy_to_ftp.py` never parsed `--files`. It fell through
  to `main()` and deployed the whole site on every scan. The workflow also
  always skipped the deploy step because `env.FTP_SERVER` was not visible to
  the step's own `if:`. And the generated taste profile was never committed.
- **Changed:**
  - `tools/deploy_to_ftp.py`: new `deploy_files_only()` and `--files` handling.
    Only the listed repo files are uploaded, under `FTP_REMOTE_PATH`, keeping
    repo-relative paths. Missing local files are skipped with a message (fails
    only when none exist); paths outside the workspace are refused. The
    nonexistent `index.html` entry was removed from the workflow's file list.
  - `.github/workflows/taste-profile-scan.yml`: FTP secrets moved to job-level
    `env` so `if: env.FTP_SERVER != ''` works; added `permissions: contents:
    write`, checkout token, and a `safe_commit_push.sh` step that commits
    `taste_profile.json` and `favcreators/public/taste-profile/taste_profile.json`.
- **Verified:** `py_compile`, YAML parse, and a mocked FTP test confirmed only
  the three listed files are uploaded.

## #2336 — value_screener_weekly discards computed picks

- **Broken:** The runner wrote picks only to `alpha_engine/data/active_picks.json`
  (overwritten by other workflows) and to `reports/value_screener_runs/`. The
  workflow had no commit step and uploaded a stale 862-byte placeholder.
- **Changed:**
  - `alpha_engine/value_screener_runner.py`: new `write_picks_json()` writes
    `alpha_engine/data/value_screener_picks.json` (schema
    `value_screener.picks.v1`, fresh `generated_at`, long+short picks) when not
    a dry run. Default path is next to `active_picks_path` (production:
    `alpha_engine/data/value_screener_picks.json`).
  - `.github/workflows/value_screener_weekly.yml`: `contents: write`, a
    freshness guard that fails if the located file's `generated_at` is not
    today (UTC), artifact upload now includes the picks JSON and run report,
    and a `safe_commit_push.sh` step commits the picks JSON + that day's report.
  - `tests/test_value_screener_runner.py`: regression test for the new file.
- **Verified:** `py_compile`, `tests/test_value_screener_runner.py`,
  `tests/test_ueps_workflow_yaml.py`.

## #2339 — weekly_score_quartile_spread has no floor and discards its JSON

- **Broken:** The step named "Check spread vs floor" only ran the analyzer,
  which has no threshold and always exits 0; `tools/data/score_pnl_analysis.json`
  was never committed (stale since 2026-05-23).
- **Changed:** Treated it as a report, matching what the code can do:
  renamed the step to "Refresh score vs PnL analysis (report)", updated the
  header comment, added `permissions: contents: write`, checkout token, and a
  `safe_commit_push.sh` step that commits `tools/data/score_pnl_analysis.json`
  weekly. A gate needs a real floor defined in the analyzer first.
- **Verified:** YAML parse; analyzer unchanged and `py_compile` passes.

## #2316 — prune-strategy-performance never finds its target

- **Broken:** `alpha_engine/data/strategy_performance.json` is gitignored and
  never committed, so the scheduled workflow ran 209 times and always printed
  "target not found ... nothing to prune".
- **Changed:** Retired the scheduled workflow by deleting
  `.github/workflows/prune-strategy-performance.yml`. The local tool
  `tools/prune_strategy_performance.py` remains for local use; its tests are
  unchanged.
- **Verified:** `tests/test_prune_strategy_performance.py` passes; workflow
  removal confirmed in git status.

## #2313 — parquet-ingest writes gitignored data and commits nothing

- **Broken:** The workflow wrote `data/parquet/` (ignored by `.gitignore` via
  `data/parquet/` and `*.parquet`), then `git add data/parquet/ || true`
  silently did nothing; no artifact upload and no consumer exists.
- **Changed:** Retired the scheduled workflow by deleting
  `.github/workflows/parquet-ingest.yml`.
- **Verified:** Workflow removal confirmed in git status.

## #2315 — quant-auditor-deep-nightly commits placeholder when claude is absent

- **Broken:** When `claude` was missing the step wrote a placeholder
  `INSUFFICIENT_DATA` result and exited 0; a failing agent was masked by
  `|| echo`; `_pushed` was never set to 1 so the push-failure warning always
  printed.
- **Changed:** `.github/workflows/quant-auditor-deep-nightly.yml` now fails
  the step with `::error::` when `claude` is unavailable, lets a non-zero agent
  exit fail the step (no `|| echo` mask), and sets `_pushed=1` only when
  `safe_push.sh` succeeds.
- **Verified:** YAML parse.
