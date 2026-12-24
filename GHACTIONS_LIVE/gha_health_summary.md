# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-24T20:39:37.546857+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-16T20:39:37.546857+00:00 → 2026-12-24T20:39:37.546857+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Deploy FC API Hotfix (3 domains) | main | 2026-12-24T20:35:47Z | 0.06 | failure | yes |
| [torontoevent.net] Run Backtests & Deploy Dashboards | main | 2026-12-24T20:32:34Z | 0.12 | failure | yes |
| CI Tests | fix/db-sync-412-refusal | 2026-12-24T20:32:25Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| CI Tests | card/home-77-docroot-large-files | 2026-12-24T20:31:16Z | 0.14 | failure | NEVER (prune candidate if dormant) |
| CI Tests | omp/fc-api-sync-log-deploy | 2026-12-24T20:26:27Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| actions-failure-guardian | main | 2026-12-24T20:26:02Z | 0.23 | failure | yes |
| Run Backtests & Deploy Dashboards | main | 2026-12-24T20:25:04Z | 0.24 | failure | yes |
| Deploy FC API Hotfix (3 domains) | fix/fc-diag-deploy-verification | 2026-12-24T20:21:25Z | 0.3 | failure | NEVER (prune candidate if dormant) |
| Deploy FindCryptoPairs to FTP | main | 2026-12-24T20:18:13Z | 0.36 | failure | yes |
| Deploy FC API Hotfix (3 domains) | omp/fc-api-sync-log-deploy | 2026-12-24T20:10:31Z | 0.49 | failure | NEVER (prune candidate if dormant) |

_(+3 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (22 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-25T01:49:11.113965+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- Alpha Engine  Daily Picks @ main — cadence 168.0h, expect resolution by 2027-01-07T01:48:18.437464+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00

- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 409.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 409.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 409.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 409.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - [torontoevent.net] Deploy Competition to Live Site — 0.42h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 54 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 4 · stack-kill: 11 · pr-close: 0 · external: 39
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 11 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (39) — the true R7 signal, investigate:
    - run 51653356980 CI Tests — cancelled at 2026-12-24T19:31:29Z (branch main)
    - run 51653356998 F821 undefined names — cancelled at 2026-12-24T19:31:29Z (branch main)
    - run 51653357018 Conflict Marker Check — cancelled at 2026-12-24T19:31:32Z (branch main)
    - run 51653356981 No stale DB passwords — cancelled at 2026-12-24T19:31:32Z (branch main)
    - run 51654990321 Conflict Marker Check — cancelled at 2026-12-24T19:43:52Z (branch main)
    - run 51655580193 Fix Survival — cancelled at 2026-12-24T19:47:11Z (branch main)
    - run 51655580132 Workflow lint (actionlint) — cancelled at 2026-12-24T19:47:11Z (branch main)
    - run 51655580214 Workflow PYTHONPATH Guard — cancelled at 2026-12-24T19:47:12Z (branch main)
    - run 51655580180 Literal Secret Ratchet — cancelled at 2026-12-24T19:47:12Z (branch main)
    - run 51655580252 Conflict Marker Check — cancelled at 2026-12-24T19:47:12Z (branch main)
    - _(+19 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.1 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (48 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Daily Per-Class Scrutiny Engine [daily] — SKIPPED(budget): latest-run probe cap reached
  - Daily Runs [daily] — SKIPPED(budget): latest-run probe cap reached
  - Data Pipeline Reliability Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - FINDTORONTOEVENTS.CA Database Backups [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deals & Freebies  Verify & Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Decile Separation Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**16** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **441** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
