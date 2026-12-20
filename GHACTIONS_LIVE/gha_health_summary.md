# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-20T08:40:04.121855+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-12T08:40:04.121855+00:00 → 2026-12-20T08:40:04.121855+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 134/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-20T08:37:29Z | 0.04 | failure | yes |
| Claude Gainer Short-Term Predictor | main | 2026-12-20T08:32:09Z | 0.13 | failure | yes |
| Daily Feed Summary | main | 2026-12-20T08:31:22Z | 0.15 | failure | yes |
| Auto-Shutdown Source Monitor | main | 2026-12-20T08:26:14Z | 0.23 | failure | NEVER (prune candidate if dormant) |
| Smart Picks Tracker | main | 2026-12-20T08:13:48Z | 0.44 | failure | NEVER (prune candidate if dormant) |
| Hub Data Sync | main | 2026-12-20T08:07:01Z | 0.55 | failure | yes |
| Gainer Predictor Scanner | main | 2026-12-20T07:56:38Z | 0.72 | failure | yes |
| Signal Recorder | main | 2026-12-20T07:55:37Z | 0.74 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-20T07:54:49Z | 0.75 | failure | NEVER (prune candidate if dormant) |
| Sign-Coherence Gate | main | 2026-12-20T07:53:00Z | 0.78 | failure | NEVER (prune candidate if dormant) |

_(+11 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (39 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00
- FINDTORONTOEVENTS.CA Database Backups @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00
- KIMI_FEB172026 - Live Trading System @ main — cadence 24.0h, expect resolution by 2026-12-20T13:40:07.617898+00:00

- resolved: Signal Tracking & Validation - Beat the Market → **resolved_flapping**
- resolved: Dynamic Universe Scanner → **resolved_flapping**
- resolved: OBI Hourly Snapshot → **escalated_still_broken**
- resolved: Low-Score Winner Tracker → **resolved_flapping**
- resolved: Portfolio Trackers (Real Money + Theory) → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 301.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 301.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 301.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 301.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - [torontoevent.net] Deploy Rise of the Claw — 3.29h running (p90 1.4h)
  - Backfill Missing Audit Trail Sources — 2.01h running (p90 3.29h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Self-Optimizing Trading Bot - Auto-Validates & Tweaks — run 50579964663 killed at 1809.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 345 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 19 · stack-kill: 9 · pr-close: 0 · external: 316
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 9 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (316) — the true R7 signal, investigate:
    - run 50571586900 Crypto Signal Engine — cancelled at 2026-12-20T02:44:18Z (branch main)
    - run 50571368127 Live Trading Monitor  Auto Refresh — cancelled at 2026-12-20T02:46:01Z (branch main)
    - run 50571381901 Sports CLV Closing Capture — cancelled at 2026-12-20T02:48:12Z (branch main)
    - run 50572222599 Sports CLV Closing Capture — cancelled at 2026-12-20T02:57:18Z (branch main)
    - run 50572813536 Deploy Competition to Live Site — cancelled at 2026-12-20T03:13:37Z (branch main)
    - run 50571310520 Rapid Fire - NOW Scanner — cancelled at 2026-12-20T03:14:10Z (branch main)
    - run 50572992159 Sports CLV Closing Capture — cancelled at 2026-12-20T03:14:13Z (branch main)
    - run 50571749824 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-20T03:16:41Z (branch main)
    - run 50571835950 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-20T03:17:07Z (branch main)
    - run 50572078116 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-20T03:18:03Z (branch main)
    - _(+296 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 3
  - Deploy FindCryptoPairs to FTP — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Full-site JS errors (live) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Full Suite Timing (non-blocking) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
  - Futures Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Genome Price Integrity Guard [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **198** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
