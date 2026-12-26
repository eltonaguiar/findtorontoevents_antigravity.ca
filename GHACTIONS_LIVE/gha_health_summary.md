# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-26T16:40:03.459765+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-18T16:40:03.459765+00:00 → 2026-12-26T16:40:03.459765+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-26T16:38:13Z | 0.03 | failure | yes |
| Strategy Health Monitor | main | 2026-12-26T16:37:22Z | 0.04 | failure | yes |
| Sports CLV Closing Capture | main | 2026-12-26T16:37:07Z | 0.05 | failure | yes |
| DB sync: reap temp PHP scripts | main | 2026-12-26T16:36:39Z | 0.06 | failure | yes |
| Strategy Funnel Hourly Refresh | main | 2026-12-26T16:34:17Z | 0.1 | failure | yes |
| Meme Coin Scanner v2  Fixed & Monitored | main | 2026-12-26T16:32:26Z | 0.13 | failure | yes |
| Claude Code Gainer ML Tracker | main | 2026-12-26T16:29:30Z | 0.18 | failure | yes |
| Spike Scanner | main | 2026-12-26T16:28:22Z | 0.19 | failure | yes |
| strategy-hub-db-publish | main | 2026-12-26T16:28:41Z | 0.19 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-26T16:27:46Z | 0.2 | failure | yes |

_(+20 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (74 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Auto-Shutdown Source Monitor @ feat/monitor-diagnosis — cadence 24.0h, expect resolution by 2026-12-26T17:39:41.250950+00:00
- CI Tests @ fix/db-sync-412-refusal — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- CI Tests @ card/home-77-docroot-large-files — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- CI Tests @ omp/fc-api-sync-log-deploy — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- Deploy FC API Hotfix (3 domains) @ fix/fc-diag-deploy-verification — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00

- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 453.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 453.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 453.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 453.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - [torontoevent.net] Spike Scanner — 0.11h running (p90 0.02h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 5
  - AsterDEX Paper Trading — run 51973830405 killed at 742.0s mid-step `Deploy dashboard to FTP` — timeout problem, not churn
  - Cross-System Signal Aggregator — run 51961753998 killed at 2122.0s mid-step `Run cross-system aggregator` — timeout problem, not churn
  - Cross-System Signal Aggregator — run 51972461558 killed at 2122.0s mid-step `Run cross-system aggregator` — timeout problem, not churn
  - Deploy Competition to Live Site — run 51961733707 killed at 1821.0s mid-step `Deploy competition files to live site via FTP` — timeout problem, not churn
  - EMA Retracement Mean Reversion Scanner — run 51970389623 killed at 919.0s mid-step `Checkout repository` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 31 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 5 · eviction-shaped: 5 · stack-kill: 5 · pr-close: 0 · external: 16
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 5 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (16) — the true R7 signal, investigate:
    - run 51956932533 Fix Survival — cancelled at 2026-12-26T13:50:56Z (branch main)
    - run 51956932547 Workflow PYTHONPATH Guard — cancelled at 2026-12-26T13:50:56Z (branch main)
    - run 51956932548 Literal Secret Ratchet — cancelled at 2026-12-26T13:50:56Z (branch main)
    - run 51956932541 Workflow lint (actionlint) — cancelled at 2026-12-26T13:50:59Z (branch main)
    - run 51965363342 Conflict Marker Check — cancelled at 2026-12-26T15:04:26Z (branch fix/trial-registry-residual-builder)
    - run 51966157439 Conflict Marker Check — cancelled at 2026-12-26T15:11:08Z (branch main)
    - run 51966157356 panel-filename-guard — cancelled at 2026-12-26T15:11:09Z (branch main)
    - run 51966157327 No stale DB passwords — cancelled at 2026-12-26T15:11:09Z (branch main)
    - run 51966157326 F821 undefined names — cancelled at 2026-12-26T15:11:10Z (branch main)
    - run 51968408807 No stale DB passwords — cancelled at 2026-12-26T15:30:49Z (branch fix/registry-family-n-and-input-validation)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **296** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
