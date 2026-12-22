# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-22T00:48:00.521073+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-14T00:48:00.521073+00:00 → 2026-12-22T00:48:00.521073+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-22T00:43:36Z | 0.07 | failure | NEVER (prune candidate if dormant) |
| Spike Scanner | main | 2026-12-22T00:42:01Z | 0.1 | failure | yes |
| gha-quality-framework | main | 2026-12-22T00:40:08Z | 0.13 | failure | NEVER (prune candidate if dormant) |
| DB Connectivity Probe (GitHub-hosted runner) | main | 2026-12-21T23:23:50Z | 1.4 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Sports CLV Closing Capture | main | 14/15 | Assert rows in the last 25h | infra 0 / bug 2 |

**R2 monitor-next-run (20 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Protected Path Guard @ hermes/coord0-adjudication-2026-12-19 — cadence 24.0h, expect resolution by 2026-12-22T01:46:44.077302+00:00
- Protected Path Guard @ fix/resolver-backfill-quarantine-time-expired-20261219 — cadence 24.0h, expect resolution by 2026-12-22T01:46:44.077302+00:00
- Protected Path Guard @ fix/main-ci-naming-anchor-tests — cadence 24.0h, expect resolution by 2026-12-22T01:46:44.077302+00:00

- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 341.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 341.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 341.58h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 341.43h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 81 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 21 · stack-kill: 28 · pr-close: 0 · external: 32
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 28 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (32) — the true R7 signal, investigate:
    - run 50902457189 [torontoevent.net] Run Backtests & Deploy Dashboards — cancelled at 2026-12-21T21:38:31Z (branch main)
    - run 50901936645 Claude's Test - Portfolio Manager — cancelled at 2026-12-21T21:50:11Z (branch main)
    - run 50902148333 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-21T21:51:21Z (branch main)
    - run 50902400331 Winner Pattern Precursor Scanner — cancelled at 2026-12-21T21:53:29Z (branch main)
    - run 50905265355 [torontoevent.net] Run Backtests & Deploy Dashboards — cancelled at 2026-12-21T21:53:49Z (branch main)
    - run 50903218930 Sustained Gainer Confluence Scanner — cancelled at 2026-12-21T21:57:42Z (branch main)
    - run 50904343337 [torontoevent.net] Spike Scanner — cancelled at 2026-12-21T22:05:59Z (branch main)
    - run 50901565119 Low-Score Winner Tracker — cancelled at 2026-12-21T22:19:40Z (branch main)
    - run 50901833519 Test Portfolios  Hourly Strategy Validation — cancelled at 2026-12-21T22:21:09Z (branch main)
    - run 50902745568 Live Picks Tracker — cancelled at 2026-12-21T22:25:25Z (branch main)
    - _(+12 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (47 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**7** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **411** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
