# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T20:39:45.723417+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T20:39:45.723417+00:00 → 2026-12-19T20:39:45.723417+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Smart Picks Tracker | main | 2026-12-19T20:38:24Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-19T20:28:39Z | 0.19 | failure | yes |
| Feed Health Check | main | 2026-12-19T20:24:12Z | 0.26 | failure | yes |
| Polymarket Prediction Market Signals (Multi-Asset) | main | 2026-12-19T20:12:12Z | 0.46 | failure | NEVER (prune candidate if dormant) |
| Winner Pattern Precursor Scanner | main | 2026-12-19T20:11:20Z | 0.47 | failure | NEVER (prune candidate if dormant) |
| ML Strategy Reviver Bridge & Standalone | main | 2026-12-19T20:11:35Z | 0.47 | failure | NEVER (prune candidate if dormant) |
| Proven Strategies Scanner | main | 2026-12-19T20:11:47Z | 0.47 | failure | NEVER (prune candidate if dormant) |
| Signal Integrator - Isolated Source Aggregator | main | 2026-12-19T20:10:18Z | 0.49 | failure | NEVER (prune candidate if dormant) |
| MySQL Trading Picks Sync | main | 2026-12-19T19:36:42Z | 1.05 | failure | NEVER (prune candidate if dormant) |
| Protected Path Guard | fix/outcome-upsert-forward-test-only | 2026-12-19T19:34:20Z | 1.09 | failure | NEVER (prune candidate if dormant) |

_(+15 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (35 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- audit3 Health Monitor @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00
- DNA Genome Daily Pipeline @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00
- Protected Path Guard @ fix/intrabar-resolver-short-sign — cadence 24.0h, expect resolution by 2026-12-20T01:47:20.845646+00:00

- resolved: Strategy Exploration (Scheduled) → **resolved_flapping**
- resolved: Copy Trader Portfolio Tracker → **resolved_flapping**
- resolved: GHA Skipped-Run Gate → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **resolved_flapping**
- resolved: Copy Trader Forward Test → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 289.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 289.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 289.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 289.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - KIMI Goldmine Data Collection — 2.44h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Crypto Signal Engine — run 50515562166 killed at 1787.0s mid-step `?` — timeout problem, not churn
  - F821 undefined names — run 50515800820 killed at 618.0s mid-step `?` — timeout problem, not churn
  - F821 undefined names — run 50523629553 killed at 609.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 221 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 10 · stack-kill: 16 · pr-close: 0 · external: 192
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 16 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (192) — the true R7 signal, investigate:
    - run 50513057218 Sports CLV Closing Capture — cancelled at 2026-12-19T16:56:20Z (branch main)
    - run 50513818449 Deploy Competition to Live Site — cancelled at 2026-12-19T17:06:44Z (branch main)
    - run 50514016600 Sports CLV Closing Capture — cancelled at 2026-12-19T17:08:59Z (branch main)
    - run 50512049140 Rapid Fire - NOW Scanner — cancelled at 2026-12-19T17:09:15Z (branch main)
    - run 50512640883 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-19T17:12:31Z (branch main)
    - run 50512948449 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-19T17:15:57Z (branch main)
    - run 50513066342 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-19T17:16:48Z (branch main)
    - run 50515111998 Deploy Competition to Live Site — cancelled at 2026-12-19T17:18:44Z (branch main)
    - run 50515342613 Sports CLV Closing Capture — cancelled at 2026-12-19T17:18:50Z (branch main)
    - run 50513393681 Claude's Test - Portfolio Manager — cancelled at 2026-12-19T17:20:35Z (branch main)
    - _(+172 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.82 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **265** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
