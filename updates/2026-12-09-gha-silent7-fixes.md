# 2026-12-09 GHA silent-failure fixes (7 workflows)

Source audit: `diag/gha_remaining_red5_silent7.md`. Each defect was confirmed on `origin/main` before editing.
Verification: `py_compile` on edited `.py`, `yaml.safe_load` on edited `.yml`, `tests/test_workflow_lint_gate.py` + `tests/test_action_pin_baseline.py`.

## Fixed

| Workflow | Broken | Change |
|---|---|---|
| `daily-picks-snapshot.yml` | Empty snapshot (total 0) and `ok:false` both exit 0 (`\|\| echo`) | Step 1 now exits 1 on `ok` false, `total == 0`, or parse failure. |
| `daily-miracle-scan.yml` | `ok:true` with all steps `FAILED` reported "completed successfully"; step was `continue-on-error` and parse errors were swallowed | Exit 1 if any step is `FAILED`, if `ok` is false, or on unparseable response; removed `continue-on-error` on that step. |
| `crypto-smart-picks.yml` + `tools/coingecko_adv_fetcher.py` | Fetcher wrote an empty ADV cache and exit 0 | Fetcher exits 1 on 0 symbols *without overwriting the cache*. Workflow keeps its deliberate fail-open but now emits `::warning::` instead of a plain echo. |
| `tools/cross_db_consistency.py` | Took the first matching table name, and returned empty when it lacked a `strategy` column, so `matched=0` | Considers every candidate table and uses the first with a `strategy` column. `__main__` exits 1 when `matched == 0` and orphaned live > 0 (workflow already uploads the artifact with `if: always()`). |
| `blacklist-reconciler.yml` | 27/27 rows `NO_LIVE_DATA` still green | New final step fails if 0 rows or >50% rows are `NO_LIVE_DATA` (after the snapshot commit, so data is still committed). |
| `claude-gainer-tracker.yml` | Self-improver failure downgraded to a warning; no-models scanner NO-OP green; weekly retrain failure echoed | Step 3 captures its exit code as an output and logs `::error::`. New final "Step 9" (`always()`) fails the job on scanner NO-OP or retrain failure, after Step 6 commit. Weekly `trigger_retraining.py` no longer `\|\| echo`. |
| `battleground-mass-backtest.yml` | 310 errors in 869 strategies, always green | New final step fails if no sweep JSON, 0 tested, or error rate >50%; warns on any errors. |
| `tools/strategy_hub.py:2009` | Commit `1cbcdea1b4d` on `main` added a fallback `os.path.join(_PANEL_DIR, cand + "_1d.csv")` without `# panel-filename-ok:`, breaking `panel-filename-guard` & `CI Tests` repo-wide | Added `# panel-filename-ok: fallback only when panel_file finds nothing` inline annotation (matches `tools/cot_pc_measure.py:47`). |

## Skipped / not done
- `battleground`: the "No Strategy class found" root cause in `real_data_sweep_runner.py` / `multi_asset_param_sweep.py` (needs design; not surgical). The gate uses a 50% threshold, since the observed rate (~36%) would make `errors > 0` permanently red.
- `claude-gainer-tracker`: the missing `.joblib` models (upstream). The job will now show red until models exist.
- `blacklist-reconciler`: the missing `systems` data source upstream.
- `daily-miracle-scan` / `daily-picks-snapshot`: upstream PHP (`daily_scan2.php`, `daily_picks.php`) not in this repo.
- `torontoevent-deploy-live-monitor` and the key leak in `updates/2026-04-27-code-review-security-audit.md` are out of scope (not among the 7).
