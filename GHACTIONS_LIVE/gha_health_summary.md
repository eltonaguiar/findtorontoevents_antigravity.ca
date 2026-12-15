# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-15T08:45:45.214881+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-07T08:45:45.214881+00:00 → 2026-12-15T08:45:45.214881+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 85/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Deploy Health Watchdog | main | 2026-12-15T08:42:53Z | 0.05 | failure | yes |
| Self-Optimizing Trading Bot - Auto-Validates & Tweaks | main | 2026-12-15T08:35:55Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-15T08:36:13Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-15T08:35:17Z | 0.17 | failure | yes |
| Live Trading Bot | main | 2026-12-15T08:34:41Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| Live Trading Bot - Canada Edition | main | 2026-12-15T08:34:38Z | 0.19 | failure | NEVER (prune candidate if dormant) |
| Backfill Missing Audit Trail Sources | main | 2026-12-15T08:19:14Z | 0.44 | failure | yes |
| Check Streamer Live Status | main | 2026-12-15T07:56:19Z | 0.82 | failure | NEVER (prune candidate if dormant) |
| Market Beating System - Crypto & Forex Priority | main | 2026-12-15T07:56:27Z | 0.82 | failure | NEVER (prune candidate if dormant) |
| Goldmine Tracker - Archive & Maintain | main | 2026-12-15T07:54:08Z | 0.86 | failure | NEVER (prune candidate if dormant) |

_(+5 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (33 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 🧠 Smart Money Intelligence @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: MySQL Stale OPEN Picks Resolver → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 181.56h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 181.56h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 181.54h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 181.39h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Meta-Strategy Permutation Engine — run 49475236539 killed at 1817.0s mid-step `Commit results` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 7 cancelled run(s) examined (7 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 6
  - external residual (6) — the true R7 signal, investigate:
    - run 49450719290 No stale DB passwords — cancelled at 2026-12-15T02:55:06Z (branch main)
    - run 49450719006 panel-filename-guard — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49450719019 Conflict Marker Check — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49452657519 Consistency Guards — cancelled at 2026-12-15T03:19:15Z (branch feat/r10-correlation-guard)
    - run 49455046492 Consistency Guards — cancelled at 2026-12-15T03:36:55Z (branch main)
    - run 49485297661 DB Sync: findtorontoevents.ca  torontoevent.net — cancelled at 2026-12-15T08:03:25Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - H-323 Equity Forward Driver [weekly] — SKIPPED(budget): latest-run probe cap reached
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **244** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
