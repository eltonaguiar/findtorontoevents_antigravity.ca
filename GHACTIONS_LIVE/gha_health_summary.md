# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-22T04:39:59.182942+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-14T04:39:59.182942+00:00 → 2026-12-22T04:39:59.182942+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-22T04:37:32Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| Branch Large File Duplicate Guard | main | 2026-12-22T04:35:47Z | 0.07 | failure | NEVER (prune candidate if dormant) |
| MySQL Stale OPEN Picks Resolver | main | 2026-12-22T04:31:44Z | 0.14 | failure | NEVER (prune candidate if dormant) |
| Claude Gainer ML  Live Scanner | main | 2026-12-22T04:28:20Z | 0.19 | failure | yes |
| Claude Code Gainer ML Tracker | main | 2026-12-22T04:26:36Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| Weekly score quartile spread | main | 2026-12-22T04:26:58Z | 0.22 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (16 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-22T05:39:57.789031+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-03T09:40:04.121855+00:00
- DNA Genome Daily Pipeline @ main — cadence 24.0h, expect resolution by 2026-12-22T09:40:04.121855+00:00

- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 345.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 345.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 345.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 345.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 36 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 6 · stack-kill: 23 · pr-close: 0 · external: 7
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 23 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (7) — the true R7 signal, investigate:
    - run 50937885124 Fix Survival — cancelled at 2026-12-22T00:44:53Z (branch main)
    - run 50937885063 Workflow PYTHONPATH Guard — cancelled at 2026-12-22T00:44:56Z (branch main)
    - run 50937885116 Literal Secret Ratchet — cancelled at 2026-12-22T00:44:57Z (branch main)
    - run 50946179589 panel-filename-guard — cancelled at 2026-12-22T01:36:45Z (branch fix/scrape-events-429-retry)
    - run 50946179651 No stale DB passwords — cancelled at 2026-12-22T01:36:46Z (branch fix/scrape-events-429-retry)
    - run 50944215082 Picks-Now Live PnL (hourly) — cancelled at 2026-12-22T01:49:37Z (branch main)
    - run 50961111334 DNA Genome Daily Pipeline — cancelled at 2026-12-22T04:00:14Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (47 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **302** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
