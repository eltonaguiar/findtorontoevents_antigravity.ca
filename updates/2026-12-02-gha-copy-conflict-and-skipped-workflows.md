# GHA copy-trader conflict masking + permanently-skipped workflows (2026-12-02)

## Scope
Read-only audit of run `46813557814` (copy-trader-intelligence) plus four
workflow YAMLs whose value is gated off. Branch: `fix/gha-copy-and-skips-2026-12-02`.

## A. copy-trader merge-conflict masking
- Run `46813557814` concluded SUCCESS while `Commit all data changes` logged
  `CONFLICT (content): Merge conflict` for 45 files (`copy_trader_intel/data/*`,
  `alpha_engine/data/active_picks.json`, `polymarket_picks.json`, ...).
- The step calls `.github/scripts/safe_commit_push.sh`, which stashes the run's
  output, runs `git pull --rebase`, then `git stash pop`. On conflict the script
  auto-resolves and re-commits, so the workflow stays green.
- **No unresolved markers were pushed:** commit `a72addae` contains zero
  `<<<<<<<` / `=======` / `>>>>>>>` lines (scanned all 45 files). A marker guard
  in the script also refuses to commit markers.
- **The workflow's own output was not lost:** all 45 conflicted files in
  `a72addae` differ from the parent `b7cddffb`, i.e. the freshly generated
  (local) version won.
- **Latent bug (fixed here):** the resolver's comment was inverted. In a
  `git stash pop`, `--ours` = HEAD/origin and `--theirs` = stashed/local (the
  markers read `<<<<<<< Updated upstream` vs `>>>>>>> Stashed changes`).
  The old code took `--ours` for generated files, then re-resolved every still-
  unmerged path with `--theirs`, so the `--ours` pass was dead code and *all*
  conflicts (including shared files this workflow does not own, e.g.
  `alpha_engine/data/meta_learner_model.json`) silently took the local version,
  risking clobbering newer origin data.
- Fix: resolve generated files with `--theirs` (local) and every other conflict
  with `--ours` (origin), staging each immediately, and emit a `::warning::`
  so conflict resolution is no longer invisible.

## B. Permanently-skipped workflows

### `.github/workflows/crypto-smart-picks.yml` — BUG
Cron is `41 */2 * * *` (always minute :41), but the backtest gate required
`MINUTE = 00`, so `run_backtest` was never true on a schedule. Fix: gate on
`HOUR = 00` only; the backtest now runs once daily on the 00:41 run.

### `.github/workflows/signal-recorder.yml` — BUG
Cron is `33 * * * *` (hourly), but combo/export/Discord steps gate on
`contains(github.event.schedule, '3 4')`, which can never match
`33 * * * *`. Fix: add a second `- cron: '3 4 * * *'` (nightly 04:03 UTC) so
the existing gate fires.

### `.github/workflows/ml-model-autotraining.yml` — BUG
`forward_tracking.db` is gitignored (`**/*.db`) and never committed, so every
fresh checkout reports "No database" and `needs_training=false` forever (zero
model files). `forward-tracking-v2.yml` uploads the DB as the
`forward-tracking-db` artifact; fix downloads the newest successful one before
the checks and grants `actions: read` so the download is permitted.

### `.github/workflows/optimize-score-thresholds.yml` — BUG
`audit_dashboard/data/dashboard_data.json` is gitignored, so `has_data` was
always false ("empty dashboard"), and the commit gate referenced a
non-existent `steps.validate-thresholds` id, so the commit could never run.
Fix: fetch the deployed payload from production (same source as
pick-funnel-nightly) and drop the dead step-id clause.

### `.github/workflows/forward_test.yml` — INTENTIONAL (no change)
Circuit-breaker thresholds (WR<45%, PF<1.0, DD>20%) are documented as
informational (`::warning::`, no failure). The workflow runs and produces
results; left as-is. (Minor unrelated nit: `os` is imported after first use in
the breaker script, only reachable when no result files exist.)

## Verification
- `actionlint` passes on all four modified workflow files.
- Replayed the old vs new stash-pop resolver in a scratch repo: old = all
  conflicts take local; new = generated files local, non-owned files origin,
  zero markers, zero unmerged paths.
- Confirmed via `git show` that `a72addae` has no conflict markers.
