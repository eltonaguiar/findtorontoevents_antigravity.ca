# 2026-12-09 GHA Live Sweep Fixes (4 Workflows)

Fixes 4 concrete workflow defects confirmed from live 2026-12-09 GitHub Actions run logs:

1. **`.github/workflows/gha-skipped-run-gate.yml`**:
   - **Broken:** Run `48281711925` failed with `[skipped-gate] cannot enumerate runs: HTTP Error 403: Forbidden` when shared `GH_PAT` hit its hourly user rate limit.
   - **Fix:** Switched `GH_TOKEN` from `secrets.GH_PAT || github.token` to `github.token` (workflow already declares `permissions: actions: read`).
2. **`.github/workflows/portfolio-trackers.yml`**:
   - **Broken:** Runs `48275147897`, `48239180432`, and `48231754068` failed with `Commit/push budget 360s exhausted before backoff; aborting` when `safe_commit_push.sh` deepened blob history on a shallow checkout.
   - **Fix:** Added `filter: blob:none` to `actions/checkout@v7` and `SAFE_COMMIT_INDEX_ONLY: "1"` to the commit/push step.
3. **`.github/workflows/battleground-mass-backtest-part2.yml`**:
   - **Broken:** Run `45782869582` logged `Import error: No module named 'yfinance'` and `'scipy'`.
   - **Fix:** Added `yfinance scipy ccxt` to the `pip install` step.
4. **`.github/workflows/worldclass-pipeline.yml`**:
   - **Broken:** `alphas` job run `48157445404` hit a parallel build race in TA-Lib (`mv: cannot move '.deps/gen_code-gen_code.Tpo' ... make Error 1/2`) under `make -j$(nproc)`.
   - **Fix:** Changed `make -j$(nproc)` to `make -j1`.

## Verification
- `yaml.safe_load` passed on all 4 edited workflow files.
- `pytest tests/test_workflow_lint_gate.py tests/test_action_pin_baseline.py` passed (22/22).
