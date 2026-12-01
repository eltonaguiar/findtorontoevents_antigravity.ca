# GitHub Actions audit by step conclusion

Generated 2026-12-01T08:21:10+00:00 · `eltonaguiar/findtorontoevents_antigravity.ca` · 410 workflows

## Why this exists

I classified `deploy-riseoftheclaw.yml` as structurally broken from its job verdict. It was green. A job-level `conclusion` hides two failures that matter, and this audit looks for both:

1. **A green job whose real work never ran** — a step guarded by `if: secrets.X != ''` is `skipped` when the secret is missing, and the job still passes. The workflow is a no-op that looks healthy.
2. **A green job that tolerated a failure** — `continue-on-error: true` turns a failing step into a passing job.

## Counts

| class | workflows |
|---|---|
| `GREEN_CLEAN` | 340 |
| `GREEN_PARTIAL` | 27 |
| `RED_NOW` | 15 |
| `DISABLED` | 13 |
| `IN_PROGRESS` | 8 |
| `NO_RUNS` | 5 |
| `GREEN_NO_WORK_OK` | 1 |
| `DEAD` | 1 |

## Red now (15)

Latest run failed. These are the ones that need work.

| workflow | age (d) | latest run |
|---|---|---|
| `.github/workflows/alpha-engine-etf.yml` | 0.06 | 46593586481 |
| `.github/workflows/clear-channel-command.yml` | 4.58 | 45875893722 |
| `.github/workflows/db-freshness-guardian.yml` | 0.04 | 46598671497 |
| `.github/workflows/db-sync-to-mirror.yml` | 0.05 | 46596667900 |
| `.github/workflows/deploy-riseoftheclaw.yml` | 0.02 | 46602380510 |
| `.github/workflows/gate-config-emit.yml` | 0.13 | 46581152456 |
| `.github/workflows/meta-strategy.yml` | 0.03 | 46599460624 |
| `.github/workflows/ops-laptop-ssh-setup.yml` | 5.01 | 45780533385 |
| `.github/workflows/ops-laptop-ssh-tunnel.yml` | 5.0 | 45781436167 |
| `.github/workflows/fetch-movies-v3.yml` | 0.04 | 46598167388 |
| `.github/workflows/sign-coherence-gate.yml` | 0.15 | 46578166289 |
| `.github/workflows/won-pnl-contradiction-backfill.yml` | 5.09 | 45767067594 |
| `.github/workflows/audit3-ledger.yml` | 0.06 | 46593573447 |
| `.github/workflows/forward-observations-ingest.yml` | 0.03 | 46600082983 |
| `dynamic/pages/pages-build-deployment` | 0.03 | 46600102542 |

## Disabled in the repo (13)

`state: disabled_manually`. Their old failures are history, not live bugs — check whether an active workflow covers the same job before re-enabling.


## Green, explicit no-work path (1)

Nothing substantive ran, but the run took a designed no-work branch (e.g. `needs_training=false` -> "Skip notification"). Correct behaviour; listed so the audit cannot be accused of hiding it.

| workflow | skipped | acknowledgement step |
|---|---|---|
| `.github/workflows/ml-model-autotraining.yml` | Generate ML Performance Report, Generate SHAP report (A8.1), Commit trained models | Skip notification |

## Green, some steps skipped by a condition (27)

Informational. Mode-dispatch workflows skip branches on purpose — `alpha-engine-live` sets `mode=full-cycle` on cron, so its `generate-only` step skips correctly. Not a bug unless the step that SHOULD have run is in this list.

| workflow | ran | skipped (conditional) |
|---|---|---|
| `.github/workflows/ai-model-portfolios-daily.yml` | 3 step(s) | Run daily portfolio engine (dry-run) |
| `.github/workflows/adaptive-trust-tuner.yml` | 3 step(s) | Pre-run hook |
| `.github/workflows/alpha-engine-live.yml` | 17 step(s) | Generate new picks |
| `.github/workflows/alpha-quant-stack.yml` | 4 step(s) | Run 90-day backtest |
| `.github/workflows/alpha-trend-catcher.yml` | 3 step(s) | Commit backtest results |
| `.github/workflows/auto-retire-daily.yml` | 1 step(s) | Commit quarantine_manifest if changed |
| `.github/workflows/bestiejob-page-qa.yml` | 1 step(s) | Upload report on failure |
| `.github/workflows/branch-large-file-dup-guard.yml` | 1 step(s) | Update job health page with timestamped alert |
| `.github/workflows/crypto-smart-picks.yml` | 4 step(s) | Run backtest (daily or on demand) |
| `.github/workflows/claude-gainer-short-term.yml` | 3 step(s) | Push results |
| `.github/workflows/consensus-outcome-tracker.yml` | 3 step(s) | Pre-run hook |
| `.github/workflows/ema-retracement-scan.yml` | 2 step(s) | Run backtest, Commit backtest results |
| `.github/workflows/db-backup-email.yml` | 3 step(s) | Send backup email |
| `.github/workflows/forward-test-new-strategies.yml` | 2 step(s) | Run forward-test tracker |
| `.github/workflows/kimi-feb172026-live.yml` | 3 step(s) | Scan for signals, Run Underdog Alpha Strategies, Send FreshPicks for new KIMI picks, Deploy to 50web |
| `.github/workflows/ml-forward-test.yml` | 1 step(s) | Run forward-test prediction cycle, Commit forward-test results |
| `.github/workflows/meme-scanner-v2.yml` | 2 step(s) | Scan meme coins, Resolve past signals |
| `.github/workflows/mutation-lifecycle-runner.yml` | 1 step(s) | Run lifecycle (apply), Commit lifecycle changes |
| `.github/workflows/optimize-score-thresholds.yml` | 1 step(s) | Run context-aware calibration, Run walk-forward validation, Run dynamic threshold optimizer, Commit  |
| `.github/workflows/resolver-step5-6-backfill.yml` | 1 step(s) | Re-resolve corrected rows |
| `.github/workflows/signal-recorder.yml` | 1 step(s) | Run combo engine (nightly at 4:03 UTC or manual), Post combo findings to Discord |
| `.github/workflows/strategy-tribunal.yml` | 2 step(s) | Run tribunal (apply) |
| `.github/workflows/swing_screener_daily.yml` | 2 step(s) | Run swing screener |
| `.github/workflows/value_resolver_quarterly.yml` | 2 step(s) | Run value resolver (thesis-break / time-stop / IV-attained) |
| `.github/workflows/validation-gates.yml` | 4 step(s) | Run anti-overfit audit (informational on push/cron) |
| `.github/workflows/anti-overfit-gate.yml` | 2 step(s) | Run anti-overfit gate (blocking) |
| `.github/workflows/walkforward-gate.yml` | 3 step(s) | Run gate (informational on push/cron) |

## No run in 14 days (1)

Scheduled but not firing, or the schedule was removed.

| workflow | last run (days ago) |
|---|---|
| `.github/workflows/strategy-performance-no-regression.yml` | 187.51 |

## Never run (5)

Declared but never executed.

- `dynamic/copilot-swe-agent/copilot`
- `dynamic/dependabot/update-graph`
- `.github/workflows/_dynamic-runner-template.yml`
- `.github/workflows/gha-scan-job.yml`
- `.github/workflows/resolver-step7-apply.yml`
