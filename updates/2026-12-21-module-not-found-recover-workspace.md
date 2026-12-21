# ModuleNotFoundError on the ARM runners: what was broken, what changed, how verified

## What was broken

Scheduled jobs on the self-hosted gx10 ARM runners failed at their `python -m <pkg>.<mod>`
step with `ModuleNotFoundError`, although the package is tracked at the exact commit the job
checked out:

| Workflow | Run | Error line |
|---|---|---|
| Claude Gainer Short-Term Predictor | 50762919216, 50783298267 | `No module named 'claude_gainer_ml'` |
| Mercury 2 Signal Scanner | 50754178459, 50763325472, 50773417018 | `No module named 'mercury2'` |
| Strategy Health Monitor | 50761939823 | `No module named 'strategy_health'` |
| OBI Hourly Snapshot | 50762465760, 50792866984 | `No module named 'ml_crypto_predictor'` |
| Conviction Picks | 50755274678 | `No module named 'cross_aggregation'` |
| Skyrocket Detector | 50777693862 | `No module named 'skyrocket_detector'` |
| Copy Trader Intelligence | 50747225904, 50764824508 | `No module named 'alpha_engine'`, plus `can't open file '.../alpha_engine/pick_freshness.py'` |
| Portfolio Trackers | 50763773054 | `No module named 'alpha_engine'` |
| Signal Integrator / Hourly Master Picks | 50760150499 / 50754370310 | `No module named 'signal_aggregator'` |
| Consensus Outcome Tracker | 50777637269, 50787615337 | `No module named 'cross_aggregation'` |

## Root cause

Not `PYTHONPATH`, and not the workflow files. **Do not add a `PYTHONPATH` line to these
steps as a fix for this error.** They already carry it where the guard requires it, it is
set to the workspace path at run time, and adding or repeating it changes nothing: the files
are absent from the working tree, not unreachable on the import path. Two facts rule that out:

- The failing steps already set `PYTHONPATH: ${{ github.workspace }}` (job level in
  copy-trader-intelligence, step level in mercury2-scan / regime-terminal / portfolio-trackers,
  and in the reusable `gha-scan-job.yml` that consensus-outcome-tracker uses). The step logs
  show the variable expanded to the workspace path, and the package still was not found.
- The same workflow files, unchanged, both passed and failed on 2026-12-21
  (claude-gainer-short-term: 50746607509 success, 50762919216 failure, 50825594083 success;
  obi-snapshot: 50792866984 failure, 50836968984 success).

The working tree on the runner did not contain the tracked files when the step ran.
Observed directly on gx10 on 2026-12-21 at 16:46-16:48 UTC: the `runner-b` and `gx10-runner-3`
workspaces held an unborn `main` branch, 0 index entries and no files, and the tree was only
materialised 12 seconds later by the next checkout. A checkout that "succeeds" on such a
workspace leaves the job to run against a blank or partial tree, and the first
`python -m` step then reports a missing package. The `Workflow PYTHONPATH Guard` does not
cover this case: it only inspects `python path/to/script.py` steps and exempts `python -m`.

## What changed

Each affected workflow gains one step directly after `actions/checkout`, the shared composite
introduced by PR #2518 (`./.github/actions/recover-workspace`). It clears stale
skip-worktree index bits, re-materialises tracked files that checkout left out, rebuilds the
tree when the index is empty, and fails the job with a clear `::error::` when a file the step
needs is still absent, instead of a misleading `ModuleNotFoundError` later.

| Workflow | Change |
|---|---|
| claude-gainer-short-term.yml | `+ Recover stale runner workspace` (required-files: `claude_gainer_ml/__init__.py claude_gainer_ml/short_term_scanner.py`) |
| mercury2-scan.yml | same step, required-files `mercury2/__init__.py mercury2/metrics_report.py` |
| strategy-health-monitor.yml | same step, required-files `strategy_health/__init__.py strategy_health/monitor.py` |
| obi-snapshot.yml | same step, required-files `ml_crypto_predictor/__init__.py ml_crypto_predictor/enhanced_models/orderbook_fetcher.py` |
| conviction-picks.yml | same step, required-files `cross_aggregation/__init__.py cross_aggregation/conviction_picks.py` |
| skyrocket-detector.yml | same step, required-files `skyrocket_detector/__init__.py skyrocket_detector/train.py skyrocket_detector/detector.py` |
| copy-trader-intelligence.yml | same step, required-files `alpha_engine/__init__.py alpha_engine/pick_freshness.py alpha_engine/active_picks_store.py copy_trader_intel/performance_tracker.py` |
| signal-integrator.yml | same step, required-files `alpha_engine/__init__.py alpha_engine/isolated_signal_integrator.py` |

Not changed here: consensus-outcome-tracker.yml (runs through `gha-scan-job.yml`, which
PR #2518 already covers), and portfolio-trackers.yml, hourly-master-picks.yml and
regime-terminal.yml (edited by PR #2518).

## How verified

- Each edited YAML parses (`yaml.safe_load`), has one `on:`, `concurrency:` and `permissions:`
  top-level key, and keeps CRLF line endings (0 LF-only lines in all 8 files).
- The recovery step is at index 1 of every edited job, immediately after checkout and before
  setup-python, and every `required-files` path exists in the repository.
- The composite's script (PR #2518 head `02225cda`) was run verbatim on gx10 (git 2.43, the
  runners' version) against a scratch clone of this repository: a healthy tree exits 0, a
  deleted required file is restored, an empty/unborn workspace is rebuilt (59,875 index
  entries, package present), and a refused fetch fails closed with exit 2.
- An earlier revision of the composite failed those checks (exit 1 on a healthy tree because
  `git ls-files` C-quotes non-ASCII paths such as `2026-11-14＊7PM＊plan/...`); that was
  reported to PR #2518 and fixed there before this change was written against it.
- A scratch reproduction of the runners' exact fetch and checkout commands on gx10, from an
  empty `.git`, produced a complete tree (59,875 entries, `alpha_engine/__init__.py` present),
  with and without `--filter=blob:none`. The failure state was reproduced only by making the
  fetch fail.
