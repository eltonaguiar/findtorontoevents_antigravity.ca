# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-20T04:39:57.789031+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-12T04:39:57.789031+00:00 → 2026-12-20T04:39:57.789031+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-20T04:37:44Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| Schema Drift Audit | main | 2026-12-20T04:24:32Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-20T04:14:17Z | 0.43 | failure | NEVER (prune candidate if dormant) |
| Backfill Missing Audit Trail Sources | main | 2026-12-20T03:56:06Z | 0.73 | failure | NEVER (prune candidate if dormant) |
| OBI Hourly Snapshot | main | 2026-12-20T03:25:17Z | 1.24 | failure | yes |
| Dynamic Universe Scanner | main | 2026-12-20T03:23:44Z | 1.27 | failure | NEVER (prune candidate if dormant) |
| Low-Score Winner Tracker | main | 2026-12-20T02:22:38Z | 2.29 | failure | yes |
| Portfolio Trackers (Real Money + Theory) | main | 2026-12-20T01:34:35Z | 3.09 | failure | yes |
| ML Battleground System F (Claws of Doom) | main | 2026-12-20T01:29:44Z | 3.17 | failure | NEVER (prune candidate if dormant) |
| Claude's Test - Portfolio Manager | main | 2026-12-20T01:29:36Z | 3.17 | failure | NEVER (prune candidate if dormant) |

_(+7 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (35 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00
- FINDTORONTOEVENTS.CA Database Backups @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00
- KIMI_FEB172026 - Live Trading System @ main — cadence 24.0h, expect resolution by 2026-12-20T13:40:07.617898+00:00

- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: Daily Feed Summary → **resolved_flapping**
- resolved: Regime Terminal  HMM Live Scanner → **resolved_flapping**
- resolved: Portfolio Trackers (Real Money + Theory) → **resolved_flapping**
- resolved: ML Battleground System F (Claws of Doom) → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 297.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 297.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 297.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 297.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Test Portfolios  Hourly Strategy Validation — 3.34h running (p90 1.69h)
  - Signal Recorder — 3.01h running (p90 1.3h)
  - Outcome Resolver  Validate Unresolved Picks — 2.87h running (p90 1.66h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Deploy Competition to Live Site — run 50570183888 killed at 1830.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 303 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 24 · stack-kill: 3 · pr-close: 0 · external: 275
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 3 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (275) — the true R7 signal, investigate:
    - run 50549902054 Sports CLV Closing Capture — cancelled at 2026-12-19T22:57:45Z (branch main)
    - run 50550789103 Sports CLV Closing Capture — cancelled at 2026-12-19T23:09:21Z (branch main)
    - run 50549041391 Deploy Competition to Live Site — cancelled at 2026-12-19T23:12:05Z (branch main)
    - run 50549335501 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-19T23:12:20Z (branch main)
    - run 50549457802 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-19T23:13:42Z (branch main)
    - run 50549655309 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-19T23:15:47Z (branch main)
    - run 50549752786 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-19T23:16:57Z (branch main)
    - run 50551970828 Sports CLV Closing Capture — cancelled at 2026-12-19T23:19:20Z (branch main)
    - run 50550082425 GHA log archive (quota-friendly) — cancelled at 2026-12-19T23:21:00Z (branch main)
    - run 50550105993 Claude's Test - Portfolio Manager — cancelled at 2026-12-19T23:21:19Z (branch main)
    - _(+255 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Survival [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**18** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **189** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
