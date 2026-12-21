# Self-hosted runners: checkout reports `not uptodate; will not remove` and the job runs against an incomplete tree

**Date:** 2026-12-21
**Workflows:** 18 files under `.github/workflows/` (list below), plus the new shared
`.github/actions/recover-workspace` composite they all call

## What was broken

On 2026-12-21 dozens of scheduled workflows on the self-hosted ARM runners
(`gx10-arm64-linux`, `-2`, `-3`) failed at the first step after checkout. The
checkout step itself reported success, but its log was full of:

```
##[error]error: Path 'gha_logs/2026-12-21/50782089654.no_logs.json' not uptodate; will not remove from working tree.
```

and then the job's real work died because files that exist at `HEAD` were
absent from the runner workspace:

| Workflow (file) | Run id | Failing step | Error line |
|---|---|---|---|
| CRYPTO SMART PICKS (`crypto-smart-picks.yml`) | 50782954650 | Refresh CoinGecko ADV cache | `python: can't open file '.../tools/coingecko_adv_fetcher.py': [Errno 2] No such file or directory` |
| GHA log archive (`gha-log-archive.yml`) | 50769586078 | Archive recent run logs | `python3: can't open file '.../tools/gha_log_archive.py': [Errno 2] No such file or directory` |
| Forward-Test New Strategies Tracker (`forward-test-new-strategies.yml`) | 50746568237 | Enforce strategy-generation freeze (P0 gate) | `python3: can't open file '.../tools/strategy_freeze_gate.py': [Errno 2] No such file or directory` |
| EMA Retracement Scanner (`ema-retracement-scan.yml`) | 50746766484 | Set up Python | `No file in ... matched to [**/requirements.txt ...]` |
| DNA Genome Daily Pipeline (`genome-daily-pipeline.yml`) | 50768131643 | Setup Python | `No file in ... matched to [genome/requirements.txt ...]` |
| Live Picks Tracker (`live_tracker.yml`) | 50779998551 | Sync live picks | `python: can't open file '.../live_picks_tracker.py': [Errno 2] No such file or directory` |
| Refresh Movies Databases (`fetch-movies-v3.yml`) | 50766971098 | Refresh and verify both database hosts | `python3: can't open file '.../tools/run_movies_refresh.py': [Errno 2] No such file or directory` |
| Regime Terminal (`regime-terminal.yml`) | 50782180197, 50752941881 | Run Regime Terminal scanner | `ModuleNotFoundError: No module named 'regime_terminal'`, then `fatal: pathspec 'STOCKS/competition/.regime_cache.json' did not match any files` |
| Rapid Validation Engine (`rapid-validation-CLAUDECODE_Feb152026.yml`) | 50785722967 | Write DB config | `rapid_validation/api/db_config.php: No such file or directory` |
| DB Sync to torontoevent.net (`db-sync-to-mirror.yml`) | 50748305919 | Deploy export runner | `FileNotFoundError: 'scripts/db_export_runner.php'` |
| Smart Picks Tracker (`smart-picks-tracker.yml`) | 50749947684 | Run smart picks engine | `can't open file '.../alpha_engine/smart_picks.py'` |
| Copy Trader Forward Test (`copy-trader-forward-test.yml`) | 50771570572 | Resolve Copy Trader Outcomes | `can't open file '.../copy_trader_intel/...` |
| Portfolio Trackers (`portfolio-trackers.yml`) | 50784117774 | Build theory tracker sidecar | `can't open file '.../tools/build_theory_...` |
| Hourly Master Picks (`hourly-master-picks.yml`) | 50773612154 | Aggregate signals | `ModuleNotFoundError: No module named 'signal_aggregator'` |
| Hub Data Sync (`hub-sync.yml`) | 50768137307 | Commit Updates | `Process completed with exit code 1` |
| ML Battleground F (`ml-battleground-f.yml`) | 50752341691 | Push Battleground F picks | `error: externally-managed-environment` |
| Run Backtests & Deploy Dashboards (`backtest-and-deploy.yml`) | 50747104378 | Run Tier 1 backtests | `An error occurred trying to start process '/usr/bin/bash' with working directory '.../KIMI_CLAW_RESEARCH_FEB162026'. No such file or directory` |

`regime-terminal.yml` shows the `git add` sibling class directly: the scanner
step never produced `STOCKS/competition/.regime_cache.json` (its module was
missing), and the unconditional `git add STOCKS/competition/.regime_cache.json`
then failed with `fatal: pathspec ... did not match any files`. That path is
also gitignored (`.gitignore:602`, `STOCKS/competition/*.json`), so it must
never be added unconditionally.

## Root cause

These runners reuse one persistent `_work/<repo>/<repo>` tree per runner
process. The checkout log shows the sequence `git clean -ffdx` ->
`git reset --hard HEAD` -> fetch -> `git checkout --force -B main`, yet the
final `checkout --force` still refused a path with `not uptodate; will not
remove` and the log contains no `Updating files: 100% (N/N)` line for the
checkout itself. Git prints that message when the path is in the index with
a `skip-worktree` bit (shown as `S` by `git ls-files -t`): `git clean` and
`git reset --hard` deliberately skip those paths, so the file is neither
restored nor deleted and every later checkout repeats the refusal.

Reproduced locally on git 2.43 semantics with a 2-file repo:

```
git update-index --skip-worktree gha_logs/old.json   # a prior job left this bit
git clean -ffdx && git reset --hard HEAD              # neither touches the path
git checkout --force -B main origin/main
  error: Path 'gha_logs/old.json' not uptodate. Cannot merge.
```

A second state was observed directly on the runners the same day: a workspace
with an unborn `HEAD` and 0 index entries, so the whole tree is absent.

Earlier fixes today (#2479, #2499, #2503) recover one hard-coded path per
workflow after the fact (`gha_logs`, `data/kalshi_snapshots`,
`tools/f821_gate.py`); that does not scale to a new timestamped file per hour.

## What changed

- **New shared composite `.github/actions/recover-workspace/action.yml`**
  (same convention as the existing `.github/actions/check-no-conflict-markers`).
  Run right after `actions/checkout`, it:
  1. fails closed on an empty or unborn index: it first rebuilds the tree from
     `origin/$GITHUB_REF_NAME` (`fetch --depth=1` + `checkout --force -B` +
     `reset --hard`), and if the index is still empty exits 2 with
     `::error::workspace index still empty after recovery`;
  2. disables a leftover `core.sparseCheckout`, clears every stale
     `skip-worktree` bit, and restores any tracked path that is still absent
     on disk from `HEAD` (logged as `::warning::`, with the count). Paths are
     handled NUL-delimited (`git ls-files -z`): this repo tracks 26 paths
     `git ls-files` C-quotes by default, and a quoted string is not a
     pathspec; a first version read them line-wise and, under `set -e`,
     aborted on every healthy workspace;
  3. with `required-files:` (optional, space-separated), exits 2 if one of
     the paths the job needs is still missing after recovery.
- **18 workflow files** call it after their checkout step (one insertion per
  `actions/checkout`, 4 in `genome-daily-pipeline.yml` which has 4 jobs):
  `crypto-smart-picks.yml`, `ema-retracement-scan.yml`,
  `forward-test-new-strategies.yml`, `gha-log-archive.yml`, `hourly-master-picks.yml`,
  `hub-sync.yml`, `live_tracker.yml`, `ml-battleground-f.yml`, `fetch-movies-v3.yml`,
  `regime-terminal.yml`, `backtest-and-deploy.yml`, `genome-daily-pipeline.yml`,
  `rapid-validation-CLAUDECODE_Feb152026.yml`, `db-sync-to-mirror.yml`,
  `smart-picks-tracker.yml`, `portfolio-trackers.yml`,
  `copy-trader-forward-test.yml`, and the reusable `gha-scan-job.yml`.
  `required-files` is set where a run named the missing file.
- `regime-terminal.yml`: the commit step now `git add`s
  `STOCKS/competition/.regime_cache.json` only when the bridge produced it
  (`test -f`), so an absent cache logs the existing "No regime_cache.json
  changes" message instead of failing with `fatal: pathspec`.

Each file keeps its own indentation and CRLF line endings.

## How verified

- `python -c "import yaml,sys;[yaml.safe_load(open(f,encoding='utf-8')) for f in sys.argv[1:]]"`
  on all 18 workflows + `action.yml`: all parse.
- No duplicated top-level key (`grep -c '^concurrency:'`, `'^permissions:'`,
  `'^on:'`, each <= 1 per file).
- `actionlint -no-color -shellcheck= <18 workflow files>`: clean.
- Repo gates run locally on this tree: `python tools/check_workflow_pythonpath.py`
  (667 invocations, 0 violations), `python tools/guard_bare_git_add.py` (OK),
  `python scripts/schedule_guard_lint.py --root .` (0 findings),
  `python scripts/lint_workflow_masking.py --fail-on-new` (0 NEW),
  `python -m pytest tests/test_schedule_guard_invariant.py -q` (38 passed).
- The composite's script was extracted from `action.yml` and run against
  throwaway git states: stale `skip-worktree` bit + file absent (restored,
  exit 0); unborn `HEAD` with no remote (exit 2 with `::error::`); empty
  index with a reachable remote (tree rebuilt, exit 0); required file absent
  after recovery (exit 2 with `::error::`).
- Healthy clone of this repo (59,873 tracked files, 26 C-quoted paths): the
  action reports no stale and no missing path, writes nothing, exits 0, and
  leaves the tree unchanged (`git status` shows only the edit under test).
  On the same clone, deleting a required file (`alpha_engine/__init__.py`) and
  a non-ASCII tracked path on disk: both are restored, exit 0. The temp
  files it uses under `$RUNNER_TEMP` are removed.
- [INFERENCE] The live effect on the gx10 runners is confirmed only by the next
  scheduled runs of the workflows above after merge; the reproduction is local.
