# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T04:39:55.057015+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T04:39:55.057015+00:00 → 2026-12-21T04:39:55.057015+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-21T04:38:23Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| Daily Feed Summary | main | 2026-12-21T04:35:20Z | 0.08 | failure | yes |
| CI Tests | main | 2026-12-21T04:30:26Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Schema Drift Audit | main | 2026-12-21T04:27:37Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Data Pipeline Reliability Test | main | 2026-12-21T03:35:39Z | 1.07 | failure | NEVER (prune candidate if dormant) |
| Claude Gainer Short-Term Predictor | main | 2026-12-21T03:30:28Z | 1.16 | failure | yes |
| Signal Tracking & Validation - Beat the Market | main | 2026-12-21T03:28:49Z | 1.19 | failure | NEVER (prune candidate if dormant) |
| Mega Mutation Live Tracker | main | 2026-12-21T03:12:14Z | 1.46 | failure | NEVER (prune candidate if dormant) |
| Crypto Signal Engine | main | 2026-12-21T03:11:19Z | 1.48 | failure | NEVER (prune candidate if dormant) |
| ALPHA ENGINE - Incubator Strategies | main | 2026-12-21T03:09:45Z | 1.5 | failure | NEVER (prune candidate if dormant) |

_(+12 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (48 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Forex Smart Picks Scanner @ main — cadence 168.0h, expect resolution by 2027-01-01T13:40:07.617898+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00

- resolved: FC-CRYPTO PRO Top Actionable Picks → **resolved_flapping**
- resolved: Crypto Signal Engine → **escalated_still_broken**
- resolved: Deploy Competition to Live Site → **resolved_flapping**
- resolved: Forward Trade Tracking v2 → **resolved_flapping**
- resolved: Master Automation Scheduler → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 321.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 321.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 321.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 321.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Coinglass DNA Scanner — 3.77h running (p90 1.34h)
  - Ops - sharded audit of all workflows (self-hosted) — 3.37h running (p90 4.5h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Master Automation Scheduler — run 50723294699 killed at 1796.0s mid-step `?` — timeout problem, not churn
  - Polymarket Prediction Market Signals (Multi-Asset) — run 50704066401 killed at 1170.0s mid-step `?` — timeout problem, not churn
  - QUAN ENGINE - Live Autonomous Scanner — run 50713698761 killed at 1520.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 340 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 29 · stack-kill: 15 · pr-close: 0 · external: 293
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 15 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (293) — the true R7 signal, investigate:
    - run 50689881622 Sports CLV Closing Capture — cancelled at 2026-12-20T22:50:30Z (branch main)
    - run 50690923289 Sports CLV Closing Capture — cancelled at 2026-12-20T22:59:48Z (branch main)
    - run 50689370159 [torontoevent.net] Spike Scanner — cancelled at 2026-12-20T23:06:23Z (branch main)
    - run 50689544872 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-20T23:10:41Z (branch main)
    - run 50689727841 Consensus Outcome Tracker — cancelled at 2026-12-20T23:11:43Z (branch main)
    - run 50689985779 Crypto Signal Engine — cancelled at 2026-12-20T23:14:40Z (branch main)
    - run 50691818481 Sports CLV Closing Capture — cancelled at 2026-12-20T23:14:53Z (branch main)
    - run 50690091987 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-20T23:16:06Z (branch main)
    - run 50690468201 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-20T23:16:28Z (branch main)
    - run 50690904849 Claude's Test - Portfolio Manager — cancelled at 2026-12-20T23:22:01Z (branch main)
    - _(+273 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.9 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.1 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - DNA Strategy Pipeline @ main — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**19** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **175** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
