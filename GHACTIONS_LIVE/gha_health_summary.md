# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T00:47:20.845646+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T00:47:20.845646+00:00 → 2026-12-18T00:47:20.845646+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| LIVE SPIKE TRADING - Autonomous Crypto Monitor | main | 2026-12-18T00:45:24Z | 0.03 | failure | yes |
| Protected Path Guard | fix/intrabar-resolver-short-sign | 2026-12-18T00:45:42Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| Deploy Competition to Live Site | main | 2026-12-18T00:45:11Z | 0.04 | failure | yes |
| Mercury 2  Signal Scanner | main | 2026-12-18T00:44:54Z | 0.04 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T00:41:10Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-18T00:39:54Z | 0.12 | failure | yes |
| GHA log archive (quota-friendly) | main | 2026-12-18T00:08:10Z | 0.65 | failure | yes |
| MOMENTUM TRACKER - Real-Time Gainer Scanner | main | 2026-12-18T00:08:21Z | 0.65 | failure | yes |
| Market Beating System - Crypto & Forex Priority | main | 2026-12-18T00:07:38Z | 0.66 | failure | yes |
| Signal Integrator - Isolated Source Aggregator | main | 2026-12-18T00:06:56Z | 0.67 | failure | yes |

_(+21 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (48 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-18T01:49:26.211378+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- Quant Auditor (deep nightly) @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- CI Tests @ fix/canonical-labels-penny-meme — cadence 24.0h, expect resolution by 2026-12-18T17:39:43.470583+00:00
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: LIVE SPIKE TRADING - Autonomous Crypto Monitor → **resolved_flapping**
- resolved: LuxAlgo Signal Generator → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 245.58h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 245.58h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 245.57h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 245.42h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Gainer Predictor Scanner — 2.63h running (p90 1.66h)
  - KIMI Goldmine Data Collection — 2.6h running (p90 1.61h)
  - Signal Tracking & Validation - Beat the Market — 2.15h running (p90 1.99h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Polymarket Prediction Market Signals (Multi-Asset) — run 50192040348 killed at 1186.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 250 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 8 · stack-kill: 6 · pr-close: 0 · external: 235
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 6 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (235) — the true R7 signal, investigate:
    - run 50130214312 Sports CLV Closing Capture — cancelled at 2026-12-17T18:56:46Z (branch main)
    - run 50132037437 Sports CLV Closing Capture — cancelled at 2026-12-17T19:10:03Z (branch main)
    - run 50131530403 [torontoevent.net] Run Backtests & Deploy Dashboards — cancelled at 2026-12-17T19:11:15Z (branch main)
    - run 50130134227 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-17T19:16:53Z (branch main)
    - run 50134756064 Sports CLV Closing Capture — cancelled at 2026-12-17T19:20:09Z (branch main)
    - run 50130826312 Claude's Test - Portfolio Manager — cancelled at 2026-12-17T19:21:45Z (branch main)
    - run 50131053775 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-17T19:22:11Z (branch main)
    - run 50132277316 Sustained Gainer Confluence Scanner — cancelled at 2026-12-17T19:27:46Z (branch main)
    - run 50136806043 Sports CLV Closing Capture — cancelled at 2026-12-17T19:29:22Z (branch main)
    - run 50133772228 [torontoevent.net] Spike Scanner — cancelled at 2026-12-17T19:33:44Z (branch main)
    - _(+215 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.82 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**16** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **178** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
