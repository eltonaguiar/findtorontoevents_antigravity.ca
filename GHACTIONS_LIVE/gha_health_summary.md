# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T08:43:22.534388+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T08:43:22.534388+00:00 → 2026-12-09T08:43:22.534388+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Workflow lint (actionlint) | fix/ml-battleground-retrain | 2026-12-09T08:40:00Z | 0.06 | failure | NEVER (prune candidate if dormant) |
| ML Battleground Daily Retrain | main | 2026-12-09T08:33:39Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | ci/discord-off-keep-trading | 2026-12-09T08:10:53Z | 0.54 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | ci/cache-efficiency-longjobs | 2026-12-09T08:08:48Z | 0.58 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/gha-silent-triage-20261208 | 2026-12-09T06:36:59Z | 2.11 | failure | NEVER (prune candidate if dormant) |
| panel-filename-guard | feat/gha-silent-triage-20261208 | 2026-12-09T06:28:13Z | 2.25 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/netliquidity-keyless | 2026-12-09T06:05:50Z | 2.63 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Workflow lint (actionlint) | main | 6/15 | No step swallows its failure silently (ratchet) | infra 0 / bug 2 |

**R2 monitor-next-run (68 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ ci/gha-runtime-qa-main-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Strategy Exploration (Scheduled) @ ci/gha-runtime-qa-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Protected Path Guard @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T13:42:38.259182+00:00
- CI Tests @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00

- resolved: gha-summary-report → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: GHA Skipped-Run Gate → **resolved_flapping**
- resolved: Rapid Fire - NOW Scanner → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 37.52h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 37.52h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 37.5h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 37.35h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Unified Audit Dashboard — 2.87h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - actions-failure-guardian — run 48239243913 killed at 1818.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 45 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 6 · stack-kill: 19 · pr-close: 0 · external: 19
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 19 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (19) — the true R7 signal, investigate:
    - run 48239145978 CI Tests — cancelled at 2026-12-09T05:54:35Z (branch main)
    - run 48239552970 CI Tests — cancelled at 2026-12-09T05:55:04Z (branch main)
    - run 48239552984 panel-filename-guard — cancelled at 2026-12-09T05:55:06Z (branch main)
    - run 48239882377 CI Tests — cancelled at 2026-12-09T06:02:36Z (branch fix/prereg-family-bars-and-td1-unit)
    - run 48242876667 CI Tests — cancelled at 2026-12-09T06:27:09Z (branch main)
    - run 48244429211 Workflow PYTHONPATH Guard — cancelled at 2026-12-09T06:31:38Z (branch main)
    - run 48244429186 guard-bare-git-add — cancelled at 2026-12-09T06:31:39Z (branch main)
    - run 48244429251 Workflow lint (actionlint) — cancelled at 2026-12-09T06:36:38Z (branch main)
    - run 48247078206 panel-filename-guard — cancelled at 2026-12-09T06:51:49Z (branch main)
    - run 48251200913 CI Tests — cancelled at 2026-12-09T07:31:42Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.9 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (42 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **366** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
