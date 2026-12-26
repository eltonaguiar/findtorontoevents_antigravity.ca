# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-26T20:39:28.950448+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-18T20:39:28.950448+00:00 → 2026-12-26T20:39:28.950448+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-26T20:38:13Z | 0.02 | failure | yes |
| Strategy Health Monitor | main | 2026-12-26T20:37:50Z | 0.03 | failure | yes |
| DB sync: reap temp PHP scripts | main | 2026-12-26T20:37:18Z | 0.04 | failure | yes |
| Strategy Funnel Hourly Refresh | main | 2026-12-26T20:34:16Z | 0.09 | failure | yes |
| Sports CLV Closing Capture | main | 2026-12-26T20:33:15Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| Meme Coin Scanner v2  Fixed & Monitored | main | 2026-12-26T20:31:41Z | 0.13 | failure | NEVER (prune candidate if dormant) |
| Spike Scanner | main | 2026-12-26T20:29:52Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| strategy-hub-db-publish | main | 2026-12-26T20:28:44Z | 0.18 | failure | yes |
| Deploy Rise of the Claw Dashboard | main | 2026-12-26T20:27:43Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Deploy Rise of the Claw | main | 2026-12-26T20:27:02Z | 0.21 | failure | NEVER (prune candidate if dormant) |

_(+29 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (79 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/db-sync-412-refusal — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- CI Tests @ card/home-77-docroot-large-files — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- CI Tests @ omp/fc-api-sync-log-deploy — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- Deploy FC API Hotfix (3 domains) @ fix/fc-diag-deploy-verification — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00
- Deploy FC API Hotfix (3 domains) @ omp/fc-api-sync-log-deploy — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00

- resolved: Auto-Shutdown Source Monitor → **escalated_scheduler_dead**
- resolved: Backfill Missing Audit Trail Sources → **resolved_flapping**
- resolved: Strategy Health Monitor → **resolved_flapping**
- resolved: Sports CLV Closing Capture → **escalated_still_broken**
- resolved: DB sync: reap temp PHP scripts → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 457.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 457.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 457.43h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 457.28h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - GHCOPILOT prospective paper monitor — 0.27h running (p90 0.03h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 8
  - AsterDEX Paper Trading — run 51973830405 killed at 742.0s mid-step `?` — timeout problem, not churn
  - AsterDEX Paper Trading — run 51981150591 killed at 744.0s mid-step `?` — timeout problem, not churn
  - AsterDEX Paper Trading — run 51995645750 killed at 743.0s mid-step `?` — timeout problem, not churn
  - AsterDEX Paper Trading — run 52002730229 killed at 743.0s mid-step `?` — timeout problem, not churn
  - Cross-System Signal Aggregator — run 51972461558 killed at 2122.0s mid-step `Run cross-system aggregator` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 41 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 8 · eviction-shaped: 13 · stack-kill: 0 · pr-close: 0 · external: 20
  - external residual (20) — the true R7 signal, investigate:
    - run 51978173882 Workflow PYTHONPATH Guard — cancelled at 2026-12-26T16:51:42Z (branch main)
    - run 51978173967 Fix Survival — cancelled at 2026-12-26T16:51:42Z (branch main)
    - run 51978173944 Workflow lint (actionlint) — cancelled at 2026-12-26T16:51:42Z (branch main)
    - run 51978173917 Conflict Marker Check — cancelled at 2026-12-26T16:51:42Z (branch main)
    - run 51978173903 Literal Secret Ratchet — cancelled at 2026-12-26T16:51:43Z (branch main)
    - run 51977614535 Sports CLV Closing Capture — cancelled at 2026-12-26T16:56:04Z (branch main)
    - run 51975909805 Deploy Competition to Live Site — cancelled at 2026-12-26T17:04:38Z (branch main)
    - run 51975906097 Cross-System Signal Aggregator — cancelled at 2026-12-26T17:15:04Z (branch main)
    - run 51978718813 Deploy Competition to Live Site — cancelled at 2026-12-26T17:35:00Z (branch main)
    - run 51979610156 Cross-System Signal Aggregator — cancelled at 2026-12-26T17:50:27Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **247** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
