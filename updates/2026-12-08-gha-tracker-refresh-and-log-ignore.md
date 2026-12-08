# GHA tracker refresh (2026-12-08) + tracker log files must not be committable

## 1. Tracker refreshed — and what changed

Re-ran the collector against the live API:

```bash
GH_TOKEN=$(gh auth token) python3 tools/gha_job_tracker.py \
  --runs-per-workflow 2 --workers 8 --max-api-calls 4000
```

Result (2,052 API calls, `meta.last_run = 2026-12-08T00:14:20Z`):

| | 2026-12-07 21:09Z | 2026-12-08 00:14Z |
|---|---|---|
| workflows | 415 | 415 |
| runs | 1,072 | **1,338** |
| jobs | 1,191 | **1,495** |
| jobs with log text | — | **1,415** |
| findings | 174 | **235** |

Coverage of the new pass: latest run captured `2026-12-08T00:04:05Z`, 1,053 runs
created in the last 24h, 3 workflows with no run in the window, 11 disabled, 80
jobs whose log GitHub no longer serves (410 → *unverified*, not passing).

**Masked failures: 0.** No job had a step fail under `continue-on-error` in this
window. That is the third independent measurement agreeing with the correction
already sent to COMS — the "silent-green from `continue-on-error`" claim in the
theorylab analysis does not reproduce. The real hidden-green class here remains
**fail-then-pass** (12 findings, 6 workflows):

| workflow | attempts |
|---|---|
| `deploy-alpha-dashboard` | 1 fail, 2 fail, 3 pass |
| `deploy-fc-frontend` | 1 fail, 2 fail, 3 pass |
| `deploy-fc-api-env-godaddy` | 1 fail, 2 pass |
| `deploy-fc-api-hotfix` | 1 fail, 2 pass |
| `model-picks-emission` | 1 fail, 2 pass |
| `real_2hour_challenge` | 1 fail, 2 pass |

These are only visible with `jobs?filter=all` — the default jobs API returns the
latest attempt and reports success.

## 2. Main was red — and the fix was already in PR #1562

`ci-tests` on `main` (run 47947688104, 2026-12-07T23:53Z) failed in both matrix
jobs:

```
no PBO artifact caps CANDIDATE at OBSERVE     FAIL
##[error]Process completed with exit code 1.
```

That is the pre-existing defect from the earlier review: the "no PBO artifact"
case asserted against the real committed `docs/strategy_hub/pbo_cscv.json`,
because `pbo_gate.apply(artifact=None)` loads the default artifact. The case is
patched in `tests/test_pbo_gate.py` inside PR #1562, so #1562 was merged
(`f8b9d2d4`, 2026-12-08T00:19Z) with the four defect fixes. It also carries the
findings from this pass:

- `[RIDER KLINES] CryptoCompare failed for AMD: HTTP Error 401` — still logged on
  `alpha-engine-fast`/`alpha-engine-live` at 22:42Z and 23:31Z, i.e. **the
  equity→crypto routing defect was live on main through the whole window** and is
  now fixed by the early `detect_asset_class()` return in `_fetch_klines()`.
- `MATICUSDT/1h|4h|1d: Exchange or symbol not found` — still logged by
  `signal-recorder` at 23:38Z, now `POLUSDT` + loud `exit_code_for()`.

## 3. New defects confirmed by the refreshed logs

### A. Script-mode invocation → `ModuleNotFoundError` (8 high findings, 3 workflows)

`paper_trading/__init__.py` and `incubator/__init__.py` **exist on main**, and the
modules are imported by package name, but the workflows invoke the files by path,
so no parent package is on `sys.path`:

```
quan-engine-live.yml:69        python quan_engine/audit_push.py
  -> [ERROR] quan_engine.audit_push: audit_trail package not available
  -> Could not import CorrHMATrend: No module named 'paper_trading'

baby-strat-forward-paper.yml:59/60/66/74   python incubator/validation/*.py
  -> [WARN] Early hatch check skipped: No module named 'incubator'
```

The proof is in the same file: `quan-engine-live.yml:63` uses
`python -m quan_engine.scanner` and works; line 69 uses the path form and fails.
Fix is `-m` plus the repo-root `sys.path.insert` (AGENTS.md "Python Import
Gotcha"). All of these are warnings today, so the runs stay green while the work
silently does not happen.

### B. Dangling script reference (`tools/etf_momentum_validate.py`)

`tools/cron_explore_strategies.py:146` runs `tools/etf_momentum_validate.py`,
which **does not exist on `origin/main`** (it exists only in the
`.kilo/worktrees/cubic-sovereign` worktree). Every `strategy-exploration` run logs:

```
python3: can't open file '.../tools/etf_momentum_validate.py': [Errno 2] No such file or directory
```

2 hits in the window. Either land the file or drop the call.

### C. `/tmp/known_drift_tests.txt` is missing when it is read (6 hits, medium)

`ci-tests` “Write known-drift quarantine list” writes the list, and a later step
reads it to build `--deselect`; the read fails in both matrix jobs:

```
grep: /tmp/known_drift_tests.txt: No such file or directory
```

When the list is empty the quarantine is a no-op, so "known drift" tests are back
in the gating run. Mechanism not proven — logged here as an observation with the
exact evidence line, not as a diagnosis.

## 4. Still open (unchanged from issue #1551)

- `fredapi` / `pandas_datareader` not installed → `DTWEXBGS`, `DGS10` absent (8 high findings).
- `NZDUSD=X upstream=CRYPTO` in `outcome-resolver` backfill.
- `data-api.binance.vision/fapi/v1/premiumIndex` 404.
- ~20 modules still list `MATICUSDT` (only `signal_recorder` was scoped).
- `data/active_picks.json`, `strategy_performance.json` missing in
  `dashboard-pick-trader`, `prediction-quality-tracker`, `cross-aggregator`.

Positive signal in the same window: `mysql-trading-sync` logs
`STOCKS#7 mistag override: symbol=RIOT/TSLA` — the `_derive_category()` fix's
downstream override is doing exactly what it should.

## 5. Fix: tracker log files were one `git add -A` away from being committed

`README_FOR_AGENTS.md` tells other agents that the `.sqlite3` **and** `logs/` are
gitignored. Only the first half was true: `**/*.sqlite3` covers the DB, but the
per-job files are `logs/<run_id>/<job_id>.log.gz`, and no existing rule matches
that extension (`.gitignore:275` is `**/logs/*.log`, not `.log.gz`).

```bash
# before
git check-ignore -v reports/gha_tracker/logs/47947688104/147077326811.log.gz
# (no output — NOT ignored, 1,415 untracked files)

# after
.gitignore:791:reports/gha_tracker/logs/   reports/gha_tracker/logs/47947688104/147077326811.log.gz
```

Added at the `.sqlite3` block in `.gitignore`:

```gitignore
# GHA job tracker working artefacts (README_FOR_AGENTS.md is the tracked part).
# The .sqlite3 is covered by **/*.sqlite3 above; the per-job logs are .log.gz,
# which no existing rule matches — 1,400+ files that must never be committed.
reports/gha_tracker/logs/
```

Verified with `git check-ignore -v --no-index` (no output before, correct rule
after) and `git status` in the worktree. No tracked file is affected; the DB and
the logs are working artefacts by design.
