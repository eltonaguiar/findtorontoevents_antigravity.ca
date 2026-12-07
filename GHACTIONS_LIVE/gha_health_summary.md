# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-07T08:41:33.692419+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-29T08:41:33.692419+00:00 → 2026-12-07T08:41:33.692419+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 87/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| guard-bare-git-add | gha-runtime-qa-batch2-20261207 | 2026-12-07T08:38:16Z | 0.05 | failure | yes |
| Workflow lint (actionlint) | gha-runtime-qa-batch2-20261207 | 2026-12-07T08:38:19Z | 0.05 | failure | yes |
| CI Tests | main | 2026-12-07T08:32:21Z | 0.15 | failure | yes |
| Self-Optimizing Trading Bot - Auto-Validates & Tweaks | main | 2026-12-07T08:32:11Z | 0.16 | failure | yes |
| CI Tests | gha-runtime-qa-batch2-20261207 | 2026-12-07T07:26:14Z | 1.26 | failure | NEVER (prune candidate if dormant) |
| CI Tests | ci/gha-runtime-qa-main-20261207 | 2026-12-07T05:25:08Z | 3.27 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | ci/gha-runtime-qa-20261207 | 2026-12-07T05:14:09Z | 3.46 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | ci/gha-runtime-qa-20261207 | 2026-12-07T05:13:35Z | 3.47 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (31 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- .github/workflows/strategy-exploration.yml @ fix/panel-filename-guard-20261205 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- CI Tests @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- .github/workflows/strategy-exploration.yml @ ci-verify2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- .github/workflows/strategy-exploration.yml @ port/findtorontoevents-ca-useful — cadence 24.0h, expect resolution by 2026-12-07T13:40:03.695978+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 2.13h running (p90 0.03h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 10 cancelled run(s) examined (10 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 3 · stack-kill: 0 · pr-close: 0 · external: 7
  - external residual (7) — the true R7 signal, investigate:
    - run 47756295408 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T05:27:39Z (branch main)
    - run 47762134742 Protected Path Guard — cancelled at 2026-12-07T06:14:49Z (branch main)
    - run 47762134777 Verification Tests — cancelled at 2026-12-07T06:14:49Z (branch main)
    - run 47768283621 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T07:02:05Z (branch main)
    - run 47770641543 Master Automation Scheduler — cancelled at 2026-12-07T07:18:20Z (branch gha-runtime-qa-batch2-20261207)
    - run 47774216055 Protected Path Guard — cancelled at 2026-12-07T07:44:16Z (branch main)
    - run 47779949598 Master Automation Scheduler — cancelled at 2026-12-07T08:24:03Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - GHA scan job (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Hierarchical Bayesian Edge Update [daily] — SKIPPED(budget): latest-run probe cap reached
  - Honest Kill Switch [daily] — SKIPPED(budget): latest-run probe cap reached
  - Hyro daily (filter + backtest) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Index All Creator Content [daily] — SKIPPED(budget): latest-run probe cap reached
  - Insider Trades Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - macd_rsi_m048 Shadow Generator [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **304** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
