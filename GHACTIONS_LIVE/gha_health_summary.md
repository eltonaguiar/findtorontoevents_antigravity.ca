# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T08:40:24.740289+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T08:40:24.740289+00:00 → 2026-12-18T08:40:24.740289+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Contested Pick Checker (Claude vs Antigravity) | main | 2026-12-18T08:39:51Z | 0.01 | failure | yes |
| ML Battleground Daily Retrain | main | 2026-12-18T08:40:05Z | 0.01 | failure | yes |
| GHA Skipped-Run Gate | main | 2026-12-18T08:28:52Z | 0.19 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T08:27:13Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-18T08:25:41Z | 0.25 | failure | yes |
| Auto-Shutdown Source Monitor | main | 2026-12-18T08:25:05Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| forward observations ingest | main | 2026-12-18T07:25:39Z | 1.25 | failure | NEVER (prune candidate if dormant) |
| Quant Auditor (deep nightly) | main | 2026-12-18T07:25:40Z | 1.25 | failure | NEVER (prune candidate if dormant) |
| Test Portfolios  Hourly Strategy Validation | main | 2026-12-18T07:23:58Z | 1.27 | failure | NEVER (prune candidate if dormant) |
| Crypto Signal Engine | main | 2026-12-18T07:18:18Z | 1.37 | failure | yes |

_(+18 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (37 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- Quant Auditor (deep nightly) @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- CI Tests @ fix/canonical-labels-penny-meme — cadence 24.0h, expect resolution by 2026-12-18T17:39:43.470583+00:00
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- CI Tests @ fix/2396-crypto-basis-fullwindow-qa — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00

- resolved: Statistical Rigor Validation - Thousands of Signals → **escalated_scheduler_dead**
- resolved: Scrape events → **resolved_flapping**
- resolved: LIVE SPIKE TRADING - Autonomous Crypto Monitor → **resolved_flapping**
- resolved: Deploy Competition to Live Site → **resolved_flapping**
- resolved: Mercury 2  Signal Scanner → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 253.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 253.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 253.45h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 253.3h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - KIMI Goldmine Data Collection — 2.33h running (p90 0.75h)
  - Claude Gainer ML  Live Scanner — 2.13h running (p90 2.1h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - QUAN ENGINE - Live Autonomous Scanner — run 50239613223 killed at 1482.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 327 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 28 · stack-kill: 0 · pr-close: 0 · external: 298
  - external residual (298) — the true R7 signal, investigate:
    - run 50211304434 Crypto Signal Engine — cancelled at 2026-12-18T02:44:28Z (branch main)
    - run 50210995769 Sports CLV Closing Capture — cancelled at 2026-12-18T02:48:00Z (branch main)
    - run 50212195835 Sports CLV Closing Capture — cancelled at 2026-12-18T02:57:37Z (branch main)
    - run 50213385963 Sports CLV Closing Capture — cancelled at 2026-12-18T03:14:17Z (branch main)
    - run 50210910560 Regime Terminal  HMM Live Scanner — cancelled at 2026-12-18T03:14:49Z (branch main)
    - run 50211734395 Crypto Signal Engine — cancelled at 2026-12-18T03:15:33Z (branch main)
    - run 50211509508 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-18T03:16:40Z (branch main)
    - run 50211618356 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-18T03:16:51Z (branch main)
    - run 50211932490 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-18T03:17:53Z (branch main)
    - run 50212019897 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-18T03:18:20Z (branch main)
    - _(+278 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.9 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Full Suite Timing (non-blocking) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
  - Futures Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Strategy Genome Evolution [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Genome Price Integrity Guard [weekly] — SKIPPED(budget): latest-run probe cap reached
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **181** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
