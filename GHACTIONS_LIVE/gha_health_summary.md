# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T00:53:25.194601+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T00:53:25.194601+00:00 → 2026-12-09T00:53:25.194601+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Meta-Strategy Permutation Engine | main | 2026-12-09T00:50:48Z | 0.04 | failure | yes |
| CI Tests | fix/gha-census-branch-scope-20261208 | 2026-12-09T00:50:57Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/fred-macro-liquidity-circuit | 2026-12-09T00:50:34Z | 0.05 | failure | NEVER (prune candidate if dormant) |
| CI Tests | hub-status-exits-221 | 2026-12-09T00:49:03Z | 0.07 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/gha-silent-triage-20261208 | 2026-12-09T00:48:45Z | 0.08 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/symbol-hygiene | 2026-12-09T00:46:14Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/p1-scheduled-reds | 2026-12-09T00:46:19Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/gha-hyro-master-health-20261208 | 2026-12-09T00:44:25Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| CI Tests | tools/gha-health-verify-20261208 | 2026-12-09T00:44:41Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| QA Market Validation | main | 2026-12-09T00:44:36Z | 0.15 | failure | NEVER (prune candidate if dormant) |

_(+15 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (57 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ ci/gha-runtime-qa-main-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Strategy Exploration (Scheduled) @ ci/gha-runtime-qa-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Protected Path Guard @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T13:42:38.259182+00:00
- CI Tests @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00

- resolved: Protected Path Guard → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: QUAN ENGINE - Live Autonomous Scanner → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 29.68h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 29.68h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 29.67h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 29.52h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 12
  - Discord Bot  Persistent — 2.45h running (p90 n/a)
  - Protected Path Guard — 0.36h running (p90 0.02h)
  - Secret Scan (M-043) — 0.11h running (p90 0.04h)
  - Cross-System Signal Aggregator — 0.11h running (p90 0.05h)
  - Secret Scan (M-043) — 0.11h running (p90 0.04h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Schedule Guard Gate — run 48195403218 killed at 606.0s mid-step `Setup Python` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 30 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 1 · stack-kill: 12 · pr-close: 0 · external: 16
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 12 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (16) — the true R7 signal, investigate:
    - run 48186072985 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T23:25:13Z (branch main)
    - run 48186245011 CI Tests — cancelled at 2026-12-08T23:25:15Z (branch main)
    - run 48186741429 CI Tests — cancelled at 2026-12-08T23:34:50Z (branch fix/ci-test-safe-commit-push-fixtures)
    - run 48188195787 CI Tests — cancelled at 2026-12-08T23:38:51Z (branch main)
    - run 48188195586 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T23:39:53Z (branch main)
    - run 48188627184 CI Tests — cancelled at 2026-12-08T23:49:57Z (branch main)
    - run 48192874616 Consistency Guards — cancelled at 2026-12-09T00:06:23Z (branch main)
    - run 48192874574 CI Tests — cancelled at 2026-12-09T00:07:06Z (branch main)
    - run 48195018119 CI Tests — cancelled at 2026-12-09T00:28:20Z (branch main)
    - run 48196958159 Sidecar Status Markdown Update · schedule · a6e99447863fd2cade8c9421453ac333dfd14e2c — cancelled at 2026-12-09T00:42:46Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 0.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.2 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.1 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (41 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - CI Tests @ fix-cluster-count-t_dd6473f4 — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**0** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **545** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
