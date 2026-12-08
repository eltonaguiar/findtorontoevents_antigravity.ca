# Concurrency `queue` estate audit — 2026-12-08

**Scope.** Every workflow file in `.github/workflows/` (418 at commit time). For each one:
what its `concurrency` block actually says, what its trigger cadence is, how long it really
runs, and an explicit **keep / change** decision.

**Why this exists.** `queue` defaults to `single`: a concurrency group holds exactly ONE
pending run, and a newer trigger **cancels and replaces** it. The replaced run never creates
a job, so nothing reports a failure — it vanishes silently. `cancel-in-progress: false`
protects only the **running** run. `queue: max` raises the pending budget to 100 (FIFO by the
time each run started waiting; GitHub does not guarantee the order) and is a validation error
together with `cancel-in-progress: true`.

**Method / data.**
* Concurrency, trigger and timeout fields: parsed from each workflow file (`yaml.safe_load`).
* Measured durations: the last **1000 workflow runs** returned by the Actions API —
  window **2026-12-08T09:26:16Z → 12:52:02Z**. 210 of 418 workflows had a completed
  run in that window; the rest are decided on declared `timeout-minutes` and trigger shape.
  *A rate is meaningless without its window and its unit of sampling* — "N runs" is not a
  period, and in this repo 1000 runs span under 3.5 hours.
* Decision rule (each row records its own basis):
  * **change** — a dropped run is lost work: shared literal group, event relay, or a writer
    whose own comment asserted that pending runs survive.
  * **keep** — measured max duration < 50% of the trigger interval (a fire cannot land inside
    a run), or read-only / latest-commit-wins / manual-dispatch-only / no concurrency block.
  * **keep-flagged** — declared timeout ≥ the trigger interval and no measured run in the
    window: runtime unverified, re-measure before trusting it.

## Headline counts

| decision | workflows |
|---|---|
| `change` | 10 |
| `keep` | 395 |
| `keep-flagged` | 1 |
| `already-queue-max` | 12 |
| **total** | **418** |

* Still on the `single` default after this run: **396** (395 keep + 1 keep-flagged).
* `queue: max` users: **22** — 10 added here, 11 pre-existing (movies/github-pages/ci-tests/copy-trader/audit-dashboard/…), 1 at job level (`deploy-fte-integrations.yml`).

## Changed in this run (queue: max added)

| workflow | group | why |
|---|---|---|
| `alpha-engine-etf.yml` | `alpha-engine-etf-push` | writer, picks additive; its own comment claimed pending runs survive |
| `alpha-engine-live.yml` | `alpha-engine-scanner` | writer; 62.8 min measured run on a 2h cron, so a dispatch inside a run was the exposed case |
| `alpha-equity-breakout.yml` | `alpha-equity-breakout-push` | writer, picks additive; its own comment claimed pending runs survive |
| `cross-aggregator.yml` | `cross-system-signal-aggregator` | writer, commits aggregated_picks.json; its own comment claimed pending runs survive |
| `dispatch-registry-changed.yml` | `fte-registry-dispatch` | event relay: every registry commit must be dispatched; a replaced pending dispatch leaves the review mirror stale |
| `dynamic-alpha-engine.yml` | `dynamic-alpha-engine-push` | writer, 2h cron, declared 77-80 min runtime; its own comment stated the false model |
| `edge-stability-daily.yml` | `edge-stability-shared` | shared literal group with the -refresh file: one pending slot, the second nightly fire replaced the other's pending run |
| `edge-stability-refresh.yml` | `edge-stability-shared` | shared literal group with the -daily file: same one-pending displacement |
| `ml-strategy-reviver.yml` | `ml-strategy-reviver` | writer, additive output; its own comment claimed pending runs survive |
| `protected-path-guard.yml` | `protected-path-guard-${{ github.event.pull_request.number || github.ref }}` | must see EVERY push; a replaced pending run leaves a pushed range unchecked |

## Flagged, not changed

| workflow | interval | declared timeout | measured median/max | note |
|---|---|---|---|---|
| `alpha-engine-fast.yml` | 60 min | 60 min | 26.6 / 33.5 min | measured max 33.5 min is >=50% of the 60 min interval — overlap possible, no evidence of lost work |

## Dependency: `queue: max` without a reaper fix still loses the queued run

`gha-queue-audit.yml` force-cancels **queued/pending runs older than 30 minutes**
(`--max-queued-min 30`). `audit-dashboard` runs 74-84 min, so a run waiting behind one full
pipeline crosses that threshold and is force-cancelled by the reaper. Raising the ceiling
fixes **displacement**; the reaper threshold is tracked separately (card `t_c48f6d39`). Until
it exceeds the longest pipeline, a queued long run is still at risk.

## Every workflow still on the `single` default (396)

`—` means the field is absent from that workflow. The full machine-readable form is
`queue_estate_decisions.json` next to this file.

| workflow | group | interval (min) | measured med/max (min) | decision | basis |
|---|---|---|---|---|---|
| `2hour_challenge.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 150 min <= 10080 min interval |
| `_dynamic-runner-template.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `_schedule-fields.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ab_analysis.yml` | `ab-analysis` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `academic-strategies-daily.yml` | `academic-strategies-daily` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `actions-failure-guardian.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 3.2 / 3.5 | **keep** | measured max 3.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `adaptive-trust-tuner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 720 | 0.9 / 0.9 | **keep** | measured max 0.9 min vs 720 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ai-leaderboard-freshness.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `ai-leaderboard-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `ai-model-portfolios-daily.yml` | `ai-model-portfolios-daily` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `ai-tournament-pipeline.yml` | `ai-tournament-pipeline` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 120 min <= 1440 min interval |
| `ai-tournament-price-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `algorithm-competition-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `alpha-engine-daily-picks.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `alpha-engine-fast.yml` | `alpha-engine-fast` | 60 | 26.6 / 33.5 | **keep-flagged** | measured max 33.5 min is >=50% of the 60 min interval — overlap possible, no evidence of lost work |
| `alpha-gainer-capture.yml` | `alpha-gainer-capture` | 60 | 1.2 / 2.0 | **keep** | measured max 2.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `alpha-quant-stack.yml` | `alpha-quant-stack` | 60 | 0.9 / 1.0 | **keep** | measured max 1.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `alpha-trend-catcher.yml` | `alpha-trend-catcher` | 240 | 1.8 / 1.8 | **keep** | measured max 1.8 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `alpha-verify-predictions.yml` | `alpha-verify-predictions` | 120 | 0.6 / 0.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `alpha-weekly-validation.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `analyst-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 2.4 / 2.9 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `anti-overfit-gate.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `asset-class-freshness-watchdog.yml` | `asset-class-freshness-watchdog` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `asterdex-paper-trading.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.9 / 1.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `audit-drift-telemetry.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.8 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `audit-frontend-manifest.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | 0.6 / 0.7 | **keep** | measured max 0.7 min vs 1440 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `audit-hourly-update.yml` | `auto-commit-main-audit-hourly-update` | 60 | 0.7 / 0.7 | **keep** | measured max 0.7 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `audit-impact-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 1.6 / 1.6 | **keep** | measured max 1.6 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `audit3-denylist-watchdog.yml` | `audit3-denylist-watchdog` | 60 | 0.6 / 0.7 | **keep** | measured max 0.7 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `audit3-evidence.yml` | `audit3-evidence` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `audit3-health.yml` | `audit3-health` | 720 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `audit3-ledger.yml` | `audit3-ledger` | 360 | 2.2 / 2.2 | **keep** | measured max 2.2 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `auto-retire-daily.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `auto-shutdown-monitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `automated-reporting.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `autonomous_trading.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 3.5 / 3.5 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `baby-strat-forward-paper.yml` | `baby-strat-forward-${{ github.event_name }}` | 60 | 18.1 / 24.9 | **keep** | measured max 24.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `backfill-features.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `backfill.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 3.4 / 3.4 | **keep** | measured max 3.4 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `backtest-and-deploy.yml` | `auto-commit-main-${{ github.workflow }}` | 120 | — | **keep** | no completed run in the sampling window; declared timeout 60 min <= 120 min interval |
| `backtest-trades-import.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `backup-verify.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `battle_test.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `battleground-mass-backtest-part2.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `battleground-mass-backtest.yml` | `auto-commit-main-${{ github.workflow }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `benchmark-comparison.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `bestiejob-page-qa.yml` | `bestiejob-page-qa-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `beta-portfolio-refresh.yml` | `beta-portfolio-refresh` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `blacklist-reconciler.yml` | `blacklist-reconciler` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `bond-agent.yml` | `bond-agent` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `branch-large-file-dup-guard.yml` | `branch-large-file-dup-guard` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `breakout-arena.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.2 / 1.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `bt-backtest-trades-sync.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `buy-now-analysis.yml` | `auto-commit-main-${{ github.workflow }}` | 360 | 0.8 / 0.8 | **keep** | measured max 0.8 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `cftc-cot-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `check-streamer-status.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 2.3 / 2.3 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `ci.yml` | `ci-${{ github.sha }}` | — | 1.1 / 3.6 | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `claude-gainer-ml-live.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.8 / 2.4 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `claude-gainer-short-term.yml` | `claude-gainer-st` | 60 | 2.0 / 2.4 | **keep** | measured max 2.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `claude-gainer-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 1.7 / 1.7 | **keep** | measured max 1.7 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `claudes-test-portfolios.yml` | `claudes-test` | 60 | 1.7 / 1.9 | **keep** | measured max 1.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `clean-ledger-v2-rebuild.yml` | `clean-ledger-v2` | 360 | 2.7 / 2.7 | **keep** | measured max 2.7 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `clear-channel-command.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `closed-picks-command.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `coinglass-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 3.3 / 3.3 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `commodities-agent.yml` | `commodities-agent` | 10080 | 1.9 / 1.9 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `conflict-marker-check.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.6 / 0.9 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `consensus-outcome-tracker.yml` | `consensus-outcome-tracker` | 60 | 1.0 / 1.1 | **keep** | measured max 1.1 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `contested-pick-checker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.6 / 0.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `continuous-improvement-monitor.yml` | `continuous-improvement-monitor` | 120 | 2.5 / 2.6 | **keep** | measured max 2.6 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `conviction-picks.yml` | `conviction-picks-discord` | 60 | 0.9 / 0.9 | **keep** | measured max 0.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `copy-trader-forward-test.yml` | `copy-trader-forward-test` | 60 | 10.9 / 11.0 | **keep** | measured max 11.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `copytrader-tracker.yml` | `copytrader-tracker` | 120 | 1.2 / 1.5 | **keep** | measured max 1.5 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `correlation-monitor.yml` | `correlation-monitor` | 360 | 3.2 / 3.2 | **keep** | measured max 3.2 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `cross-db-audit.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `crypto-intraday-sim.yml` | `auto-commit-main-${{ github.workflow }}` | 60 | 2.1 / 2.3 | **keep** | measured max 2.3 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `crypto-ml-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.5 / 2.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `crypto-ohlcv-refresh.yml` | `crypto-ohlcv-refresh` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 240 min interval |
| `crypto-smart-picks.yml` | `crypto-smart-picks` | 120 | 1.8 / 2.5 | **keep** | measured max 2.5 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `crypto-test-portfolios.yml` | `crypto-test-portfolios` | 240 | 9.0 / 9.0 | **keep** | measured max 9.0 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `crypto-winner-scan.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.3 / 0.3 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `daily-feed-summary.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 0.9 / 1.4 | **keep** | measured max 1.4 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `daily-miracle-scan.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `daily-picks-snapshot.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `daily-prices-yf-refresh.yml` | `daily-prices-yf-refresh` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `daily-scrutiny-engine.yml` | `daily-scrutiny-engine` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `daily-top-picks-filter.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 4.0 / 4.0 | **keep** | measured max 4.0 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `daily_runs.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `darwin-evolution.yml` | `auto-commit-main-${{ github.workflow }}` | 60 | 6.1 / 13.6 | **keep** | measured max 13.6 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `dashboard-pick-trader.yml` | `dashboard-pick-trader` | 60 | 1.0 / 2.5 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `data-pipeline-test.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 4.5 / 4.5 | **keep** | measured max 4.5 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `db-backup-email.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `db-credentials-test.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `db-freshness-guardian.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.5 / 1.8 | **keep** | measured max 1.8 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `db-password-leak-guard.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.6 / 1.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `db-sync-bidirectional.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `db-sync-to-mirror.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `deals-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `decile-separation-test.yml` | `decile-separation-test` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `deploy-alpha-dashboard.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `deploy-battleground-ftp.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.9 / 1.4 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `deploy-competition-to-site.yml` | `ftp-deploy-audit-dashboard-${{ github.ref }}` | — | 1.0 / 1.2 | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `deploy-fc-api-env-godaddy.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `deploy-fc-api-hotfix.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `deploy-fc-frontend.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `deploy-findcryptopairs-ftp.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.9 / 1.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `deploy-friendtracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `deploy-movies-status-oracle.yml` | `movies-status-oracle-deploy` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `deploy-movieshows2.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `deploy-movieshows3-hotfix.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `deploy-vetted-picks.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.3 / 2.3 | **keep** | measured max 2.3 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `discord-bot.yml` | `discord-bot` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 355 min <= 360 min interval |
| `discord-heartbeat.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 0.7 / 0.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `discord-token-selftest.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `discord_status.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.6 / 0.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `dna-mutation-cycle.yml` | `dna-mutation-cycle` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `dna_strategy_pipeline.yml` | `dna-strategy` | 240 | 4.7 / 4.7 | **keep** | measured max 4.7 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `dxy-state-update.yml` | `dxy-state-update` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `dynamic-universe.yml` | `dynamic-universe` | 120 | 0.9 / 0.9 | **keep** | measured max 0.9 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `edge-decay-check.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `ema-retracement-scan.yml` | `ema-retracement-scanner` | 60 | 1.6 / 1.9 | **keep** | measured max 1.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `enhanced-ml-crypto.yml` | `enhanced-ml-crypto` | 120 | 13.1 / 13.1 | **keep** | measured max 13.1 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `eq-forward-tracker.yml` | `eq-forward-tracker` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `equities-agent.yml` | `equities-agent` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `etf-agent.yml` | `etf-agent` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `etf-bond-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `etf-forward-tracker.yml` | `etf-forward-tracker` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `etf-trend-forward-month-end.yml` | `etf-trend-forward-month-end` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `fast-stocks-competition.yml` | `fast-stocks-competition` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 5 min <= 240 min interval |
| `fc-crypto-pro.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 0.8 / 0.8 | **keep** | measured max 0.8 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `feature-signals-hourly.yml` | `feature-signals-hourly` | 480 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 480 min interval |
| `feature-stability-check.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 10080 min interval |
| `feed-health.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.8 / 2.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `fix-battleground.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `fix-ghost-cards.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `forex-agent.yml` | `forex-agent` | 240 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `forex-smart-picks.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 1.8 / 2.0 | **keep** | measured max 2.0 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `forward-benchmark-ledger.yml` | `forward-benchmark-ledger` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 20 min <= 1440 min interval |
| `forward-ledger-sync.yml` | `forward-ledger-sync` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `forward-observations-ingest.yml` | `forward-observations-ingest` | 360 | 1.7 / 1.7 | **keep** | measured max 1.7 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `forward-signal-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 14.5 / 14.5 | **keep** | measured max 14.5 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `forward-test-new-strategies.yml` | `forward-test-new-strategies` | 360 | 1.8 / 1.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `forward-tracking-v2.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.8 / 2.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `forward_test.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.3 / 2.3 | **keep** | measured max 2.3 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `fred-macro-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 360 min interval |
| `full-suite-timing.yml` | `full-suite-timing` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 40 min <= 10080 min interval |
| `funding-rate-collector.yml` | `funding-rate-collector` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 5 min <= 1440 min interval |
| `futures-agent.yml` | `futures-agent` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `fx-cost-overlap.yml` | `fx-cost-overlap` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 10080 min interval |
| `gainer-predictor.yml` | `gainer-predictor-scan` | 60 | 14.7 / 16.0 | **keep** | measured max 16.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `gate-config-emit.yml` | `gate-config-emit` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `genome-daily-pipeline.yml` | `genome-daily` | 180 | 27.2 / 27.2 | **keep** | measured max 27.2 min vs 180 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `genome-evolution.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `gha-failure-digest.yml` | `${{ github.workflow }}` | 120 | 1.3 / 1.4 | **keep** | measured max 1.4 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `gha-health-audit.yml` | `gha-health-audit` | 240 | 2.2 / 2.2 | **keep** | measured max 2.2 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `gha-quality-framework.yml` | `gha-quality-framework` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 360 min interval |
| `gha-queue-audit.yml` | `gha-queue-reaper` | 240 | 1.2 / 1.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `gha-scan-job.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `gha-skipped-run-gate.yml` | `gha-skipped-run-gate` | 120 | 2.6 / 2.9 | **keep** | measured max 2.9 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `gha-stale-workflows-audit.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `gha-summary-report.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 360 min <= 360 min interval |
| `gha-workflow-audit.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `gha-workflow-census.yml` | `gha-workflow-census` | 360 | 1.0 / 1.0 | **keep** | measured max 1.0 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ghcopilot-paper-monitor.yml` | `ghcopilot-paper-monitor` | 60 | 1.0 / 1.0 | **keep** | measured max 1.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `goldmine-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `growth-stock-screener-daily.yml` | `growth-stock-screener-${{ github.event_name ==` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 10080 min interval |
| `guard-bare-git-add.yml` | `guard-bare-git-add-${{ github.ref }}` | 1440 | 0.6 / 0.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `guard-ops-workflows.yml` | `guard-ops-workflows-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `h004-backtest.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `h103-forward-logger.yml` | `h103-forward-logger` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `hc-parity.yml` | `hc-parity` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `hierarchical-bayes.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `hindsight-learner.yml` | `hindsight-learner` | 60 | 4.2 / 4.2 | **keep** | measured max 4.2 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `hoffman-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.7 / 0.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `honest-kill-switch.yml` | `${{ github.workflow }}-${{ github.ref }}` | 720 | 0.7 / 0.7 | **keep** | measured max 0.7 min vs 720 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `hourly-master-picks.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.9 / 1.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `hub-sync.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.9 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `hypothesis-registry-guard.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `hyro-bridge-regen.yml` | `hyro-bridge-regen` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `hyro-daily.yml` | `hyro-daily` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `incidents-enhancements-nightly.yml` | `incidents-enhancements` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `incubator-pipeline.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `incubator-strategies.yml` | `incubator-strategies` | 120 | 0.8 / 0.8 | **keep** | measured max 0.8 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `index-creator-content.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `insider-trades-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `kalshi-snapshot.yml` | `kalshi-snapshot` | 360 | 0.9 / 0.9 | **keep** | measured max 0.9 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `kimi-feb172026-live.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 3.4 / 7.4 | **keep** | measured max 7.4 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `kimi-goldmine-collector.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 2.1 / 2.2 | **keep** | measured max 2.2 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `live-monitor-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.0 / 1.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `live_spike_trading.yml` | `live-spike-trading` | 120 | 14.9 / 14.9 | **keep** | measured max 14.9 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `live_tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.0 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `live_trading.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.2 / 2.2 | **keep** | measured max 2.2 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `live_trading_canada.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 1.4 / 1.4 | **keep** | measured max 1.4 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `low-score-tracker.yml` | `low-score-tracker` | 60 | 2.0 / 2.1 | **keep** | measured max 2.1 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `luxalgo-signals.yml` | `luxalgo-signals` | 60 | 1.8 / 2.3 | **keep** | measured max 2.3 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `macd-rsi-m048-shadow-daily.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `market_beating.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 2.3 / 2.3 | **keep** | measured max 2.3 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `masking-policy-lint.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.7 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `master-automation-scheduler.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.0 / 1.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `master-picks-health.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `mega-mutation-tracker.yml` | `mega-mutation-tracker` | 60 | 0.8 / 1.4 | **keep** | measured max 1.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `meme-scanner-v2.yml` | `meme-scanner-v2-${{ github.ref }}` | 60 | 0.6 / 1.2 | **keep** | measured max 1.2 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 26 runs) — a fire cannot land inside a run |
| `meme-scanner.yml` | `meme-scanner-${{ github.ref }}` | 120 | 0.8 / 0.9 | **keep** | measured max 0.9 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `mercury2-retrain.yml` | `mercury2-retrain-${{ github.event_name }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `mercury2-scan.yml` | `mercury2-scan` | 60 | 2.5 / 2.9 | **keep** | measured max 2.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `meta-strategy.yml` | `auto-commit-main-${{ github.workflow }}` | 60 | 2.3 / 2.5 | **keep** | measured max 2.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `mirror-site.yml` | `mirror-site` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 90 min <= 360 min interval |
| `missed-opportunity-scan.yml` | `missed-opportunity-scan` | 60 | 0.8 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `ml-battleground-f.yml` | `ml-battleground-f` | 60 | 0.8 / 0.9 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `ml-battleground-retrain.yml` | `superpowers-retrain-${{ github.event_name }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `ml-feedback-loop.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.8 / 0.8 | **keep** | measured max 0.8 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ml-feedback-retrain.yml` | `ml-feedback-retrain` | 720 | 1.9 / 1.9 | **keep** | measured max 1.9 min vs 720 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ml-forward-test.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 240 min interval |
| `ml-gatekeeper-train-ab.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 60 min <= 1440 min interval |
| `ml-health-monitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.7 / 0.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `ml-model-autotraining.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 7.3 / 7.3 | **keep** | measured max 7.3 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ml-monthly-retrain.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 180 min <= 1440 min interval |
| `ml-staleness-watchdog.yml` | `ml-staleness-watchdog` | 1440 | 0.6 / 0.6 | **keep** | measured max 0.6 min vs 1440 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `model-picks-emission.yml` | `model-picks-emission` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 20 min <= 1440 min interval |
| `momentum-catcher.yml` | `momentum-catcher-writer` | 60 | 1.3 / 1.6 | **keep** | measured max 1.6 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `momentum-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 1.6 / 1.6 | **keep** | measured max 1.6 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `momentum-tracker.yml` | `momentum-tracker` | 60 | 0.7 / 0.8 | **keep** | measured max 0.8 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `money-ready-registry-gate.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 1.1 / 1.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `money-ready-snapshot.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `monthly-calibrator-refit.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `monthly-tournament.yml` | `monthly-tournament` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `multi-asset-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 2.0 / 2.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `mutation-analysis-report.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `mutation-lab.yml` | `mutation-lab` | 180 | 3.9 / 5.8 | **keep** | measured max 5.8 min vs 180 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `mutation-lifecycle-runner.yml` | `mutation-lifecycle-runner` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `mysql-stale-picks-resolver.yml` | `mysql-stale-picks-resolver` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `mysql-trading-sync.yml` | `mysql-trading-sync` | 60 | 5.5 / 6.3 | **keep** | measured max 6.3 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `mysql_dedup_fix.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `news-video-healthcheck.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `no-stale-db-passwords.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.6 / 1.5 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `non-crypto-ab-test.yml` | `non-crypto-ab-test` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 10080 min interval |
| `now-scanner.yml` | `now-scanner` | 60 | 4.0 / 4.6 | **keep** | measured max 4.6 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `obi-snapshot.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.2 / 2.2 | **keep** | measured max 2.2 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `operator-review-today.yml` | `operator-review-today` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `ops-ftp-docroot-probe.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-ftp-docroot-test.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-ftp-locate.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-ftp-matrix.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-ftp-names.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-ftp-php-test.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-htaccess-audit.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `ops-log-audit.yml` | `—` | 60 | 1.5 / 1.6 | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `optimize-score-thresholds.yml` | `optimize-scores` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `outcome-resolver.yml` | `outcome-resolver` | 60 | 6.3 / 6.5 | **keep** | measured max 6.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `overnight-mutations.yml` | `mutations` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 360 min <= 10080 min interval |
| `panel-filename-guard.yml` | `panel-filename-guard-${{ github.ref }}` | — | 1.1 / 2.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `paper-pilot-daily.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `parquet-ingest.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.2 / 2.2 | **keep** | measured max 2.2 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `pead-shadow-collector.yml` | `pead-shadow-collector` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 35 min <= 10080 min interval |
| `peer-claim-verification.yml` | `peer-claim-verification` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 10080 min interval |
| `penny-skyrocket-runner.yml` | `penny-skyrocket-runner` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `penny-stock-picks.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | 10.2 / 10.2 | **keep** | measured max 10.2 min vs 10080 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `php52-compat-lint.yml` | `php52-compat-lint-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `php52-gate.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `pick-data-quality-gate.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `pick-flow-snapshot-fast.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `pick-funnel-nightly.yml` | `pick-funnel-nightly` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `pick-monitor-30min.yml` | `pick-monitor-30min-writer` | 120 | 1.2 / 1.3 | **keep** | measured max 1.3 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `picks-now-live-pnl.yml` | `picks-now-live-pnl` | 60 | 4.8 / 5.0 | **keep** | measured max 5.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `picks-now-refresh.yml` | `auto-commit-main-${{ github.workflow }}` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 360 min interval |
| `picks_dispatch.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 1.0 / 1.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `poc-picks-checkpoint.yml` | `poc-picks-checkpoint` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `pod-emission-audit.yml` | `—` | 1440 | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `pod-equity-breakout-emit.yml` | `pod-equity-breakout-emit` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `pod-h201-forward-clock.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `polymarket-signals.yml` | `polymarket-signals` | 60 | 7.3 / 8.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `populate-alpha-macro-daily.yml` | `populate-alpha-macro` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `portfolio-tracker.yml` | `portfolio-tracker` | 60 | 1.1 / 1.2 | **keep** | measured max 1.2 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `portfolio-trackers.yml` | `portfolio-trackers` | 60 | 2.9 / 3.3 | **keep** | measured max 3.3 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `pre-spike-scan.yml` | `pre-spike-scan` | 60 | 1.3 / 1.3 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `prediction-market-agents.yml` | `prediction-market-agents` | 120 | 3.1 / 3.4 | **keep** | measured max 3.4 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `prediction-quality-tracker.yml` | `prediction-quality-tracker` | 60 | 1.0 / 2.3 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `proven-strategies-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 3.8 / 3.8 | **keep** | measured max 3.8 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `provenance-verify.yml` | `auto-commit-main-${{ github.workflow }}` | 60 | 1.0 / 1.0 | **keep** | measured max 1.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `prune-strategy-performance.yml` | `prune-strategy-performance` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 5 min <= 1440 min interval |
| `qa-market-validation.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 9.7 / 10.7 | **keep** | measured max 10.7 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `quan-engine-live.yml` | `quan-engine-live` | 60 | 2.6 / 3.5 | **keep** | measured max 3.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 9 runs) — a fire cannot land inside a run |
| `quant-auditor-deep-nightly.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `quant-auditor-fast-pr.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.6 / 0.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `queue-reaper-selftest.yml` | `queue-reaper-selftest` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `quick-guess-ml.yml` | `quick-guess-ml` | 60 | 2.4 / 2.4 | **keep** | measured max 2.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `rapid-validation-CLAUDECODE_Feb152026.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 0.6 / 0.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `real_2hour_challenge.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `realtime-challenge.yml` | `realtime-challenge` | 60 | 0.9 / 1.1 | **keep** | measured max 1.1 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 14 runs) — a fire cannot land inside a run |
| `recommended-portfolio.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.3 / 1.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `refresh-creator-updates.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `refresh-top-movies.yml` | `${{ github.workflow }}-${{ github.ref }}` | 360 | 0.9 / 0.9 | **keep** | measured max 0.9 min vs 360 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `regime-detector.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `regime-terminal.yml` | `regime-terminal` | 60 | 2.4 / 3.2 | **keep** | measured max 3.2 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `research-orchestrator.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `resolver-step5-6-backfill.yml` | `resolver-step5-6-backfill` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `resolver-step7-apply.yml` | `resolver-step7-apply` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `riseoftheclaw-weekly-backtest.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `robust-edge-miner.yml` | `robust-edge-miner` | 720 | 3.2 / 3.2 | **keep** | measured max 3.2 min vs 720 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `rsi5070-forward-snapshot.yml` | `rsi5070-forward-snapshot` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `runner-smoke-test-linux.yml` | `runner-smoke-test-${{ github.event.inputs.labe` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `runner-smoke-test.yml` | `—` | — | — | **keep** | no workflow-level concurrency block — no group to queue in; adding one is a separate change |
| `schedule-guard-gate.yml` | `schedule-guard-${{ github.ref }}` | — | 1.8 / 2.5 | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `schema-drift-audit.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `schema-drift-watchdog.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | 0.7 / 0.7 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `scrape-events.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `sec-edgar-fetch.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `secret-rotation-check.yml` | `secret-rotation-check` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `secret-rotation-reminder.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `secret-scan.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | 2.2 / 2.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `self_optimizing_trading.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.9 / 2.9 | **keep** | measured max 2.9 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `send-accountability-reminders.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.1 / 0.2 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `sidecar-status-update.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 0.8 / 0.8 | **keep** | measured max 0.8 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `sign-coherence-gate.yml` | `sign-coherence-gate` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `signal-engine.yml` | `crypto-signal-engine-writer` | 60 | 3.5 / 4.0 | **keep** | measured max 4.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `signal-integrator.yml` | `signal-integrator` | 60 | 2.3 / 2.4 | **keep** | measured max 2.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `signal-quality-monitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 1.6 / 2.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `signal-recorder.yml` | `signal-recorder-scan` | 60 | 3.2 / 3.5 | **keep** | measured max 3.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `signal_tracking.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 4.5 / 5.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `simulation-picks-resolver.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `skyrocket-detector.yml` | `auto-commit-main-${{ github.workflow }}` | 60 | 3.6 / 3.8 | **keep** | measured max 3.8 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `sleeve-daily.yml` | `sleeve-daily` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `smart-money-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | 1.1 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `smart-picks-tracker.yml` | `smart-picks-publish` | 60 | 1.0 / 1.1 | **keep** | measured max 1.1 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `social-prediction-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 6.5 / 6.5 | **keep** | measured max 6.5 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `social_investigation.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | 0.7 / 0.7 | **keep** | measured max 0.7 min vs 1440 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `specialized-scanners.yml` | `specialized-scanners` | 240 | 4.0 / 4.0 | **keep** | measured max 4.0 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `spike-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 0.6 / 0.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `sports-betting-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 180 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `sports-data-snapshots.yml` | `sports-data-snapshots` | 60 | — | **keep** | no completed run in the sampling window; declared timeout 8 min <= 60 min interval |
| `sports-forensics-weekly.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `sports-prediction-market-sync.yml` | `sports-prediction-market-sync` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 360 min interval |
| `sports-smoke-and-e2e.yml` | `sports-smoke-${{ github.ref }}` | 60 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `spy-data-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `stale-branch-cleanup.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `statistical_validation.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `stock-picks-writer.yml` | `stock-picks-writer` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `stocks-daily-stocksunify.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `stocks-daily.yml` | `stocks-daily-generator` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `stocksunify2-ledger-port.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `stocksunify2-pull.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 5 min <= 1440 min interval |
| `strategy-exploration.yml` | `auto-commit-main-${{ github.workflow }}` | 360 | — | **keep** | no completed run in the sampling window; declared timeout 120 min <= 360 min interval |
| `strategy-forward-tester.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 1.2 / 1.3 | **keep** | measured max 1.3 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `strategy-funnel-hourly.yml` | `auto-commit-main-strategy-funnel-hourly` | 60 | 2.0 / 2.4 | **keep** | measured max 2.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `strategy-health-monitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 2.8 / 2.8 | **keep** | measured max 2.8 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `strategy-health-report.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `strategy-hub-db-publish.yml` | `strategy-hub-db-publish` | 60 | 1.4 / 1.6 | **keep** | measured max 1.6 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `strategy-perf-by-class-rebuild.yml` | `strategy-perf-by-class` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 1440 min interval |
| `strategy-performance-no-regression.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `strategy-tribunal.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `sustained-gainer-scan.yml` | `sustained-gainer-scan` | 60 | 0.8 / 1.9 | **keep** | measured max 1.9 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `swarm-janitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 1440 min interval |
| `swarm-pick-review.yml` | `swarm-pick-review` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 1440 min interval |
| `swarm-sync-v2.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.6 / 1.5 | **keep** | measured max 1.5 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 7 runs) — a fire cannot land inside a run |
| `swing_screener_daily.yml` | `ueps-swing-screener-${{ github.event_name == '` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 10080 min interval |
| `system-health-check.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 1.4 / 1.7 | **keep** | measured max 1.7 min vs 120 min trigger interval (window 2026-12-08T09:26-12:52Z, 2 runs) — a fire cannot land inside a run |
| `taste-profile-scan.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `test-fast.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `test-portfolios.yml` | `test-portfolios` | 60 | 0.8 / 1.0 | **keep** | measured max 1.0 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 3 runs) — a fire cannot land inside a run |
| `top-gainers-scan.yml` | `top-gainers-scanner` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `torontoevent-algorithm-refresh.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `torontoevent-backtest-and-deploy.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 90 min <= 240 min interval |
| `torontoevent-deploy-competition.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 1.0 / 1.3 | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `torontoevent-deploy-live-monitor.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | push-triggered: newest commit wins; queue: max would run superseded commits after the newer one |
| `torontoevent-deploy-riseoftheclaw.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 4.5 / 5.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `torontoevent-goldmine-tracker.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `torontoevent-rapid-validation.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.7 / 0.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `torontoevent-spike-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.6 / 9.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `traditional-test-portfolios.yml` | `traditional-test-portfolios` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `tribunal-runtime-gate.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 0.9 / 1.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `tv-paper-tpsl-watchdog.yml` | `${{ github.workflow }}-${{ github.ref }}` | 60 | 0.6 / 0.8 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `tv-strategy-scanner.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | 0.7 / 0.7 | **keep** | measured max 0.7 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `ueps-pick-runner.yml` | `ueps-pick-runner-${{ github.event_name == 'pus` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 240 min interval |
| `ueps_smoke_tests.yml` | `ueps-smoke-${{ github.event_name == 'push' && ` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `universe-expander.yml` | `universe-expander` | 240 | 1.3 / 1.3 | **keep** | measured max 1.3 min vs 240 min trigger interval (window 2026-12-08T09:26-12:52Z, 1 runs) — a fire cannot land inside a run |
| `update-creator-news.yml` | `${{ github.workflow }}-${{ github.ref }}` | 120 | 4.9 / 5.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `validate-hf-asset-class.yml` | `${{ github.workflow }}-${{ github.ref }}` | 1440 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `validation-gates.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 3.1 / 5.4 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `value_resolver_quarterly.yml` | `ueps-value-resolver-${{ github.event_name == '` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 1440 min interval |
| `value_screener_weekly.yml` | `ueps-value-screener-${{ github.event_name == '` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 45 min <= 10080 min interval |
| `verification-tests.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 1.8 / 2.9 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `verified-pilot-daily.yml` | `verified-pilot-daily` | 1440 | — | **keep** | no completed run in the sampling window; declared timeout 25 min <= 1440 min interval |
| `volatile-alt-scanner.yml` | `volatile-alt-scanner` | 60 | 0.7 / 1.4 | **keep** | measured max 1.4 min vs 60 min trigger interval (window 2026-12-08T09:26-12:52Z, 4 runs) — a fire cannot land inside a run |
| `walk-forward-backtest.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 120 min <= 10080 min interval |
| `walkforward-gate.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | 2.1 / 2.1 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `weekly-filter.yml` | `auto-commit-main-${{ github.workflow }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `weekly-scorecard.yml` | `weekly-scorecard` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 30 min <= 10080 min interval |
| `weekly-strategy-scorecard.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | no completed run in the sampling window; declared timeout 15 min <= 10080 min interval |
| `weekly_score_quartile_spread.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `what-worked-insights.yml` | `${{ github.workflow }}-${{ github.ref }}` | 240 | — | **keep** | no completed run in the sampling window; declared timeout 10 min <= 240 min interval |
| `winner-pattern-scanner.yml` | `winner-pattern-scanner-writer` | 60 | 1.4 / 1.5 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `won-pnl-contradiction-backfill.yml` | `won-pnl-backfill` | — | — | **keep** | manual-dispatch only: no repeated trigger to displace a pending run |
| `workflow-lint.yml` | `workflow-lint-${{ github.ref }}` | — | 0.7 / 1.0 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `worldclass-intelligence.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | 3.6 / 3.6 | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `worldclass-pipeline.yml` | `${{ github.workflow }}-${{ github.ref }}` | 10080 | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
| `wsl-runner-manager.yml` | `${{ github.workflow }}-${{ github.ref }}` | — | — | **keep** | cancel-in-progress: true — newest run supersedes; `queue: max` is invalid with it (validation error) |
