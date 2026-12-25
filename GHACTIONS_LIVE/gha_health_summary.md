# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-25T16:39:19.548461+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-17T16:39:19.548461+00:00 → 2026-12-25T16:39:19.548461+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 89/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/closed-picks-pnl-units | 2026-12-25T16:37:07Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-25T16:28:25Z | 0.18 | failure | yes |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (49 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ fix/db-sync-verify-retry-and-stale-tmp — cadence 24.0h, expect resolution by 2026-12-26T13:41:03.369971+00:00
- Auto-Shutdown Source Monitor @ feat/monitor-diagnosis — cadence 24.0h, expect resolution by 2026-12-26T17:39:41.250950+00:00
- CI Tests @ fix/db-sync-412-refusal — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00

- resolved: SEC EDGAR  Insider Trades & 13F Holdings → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 429.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 429.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 429.43h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 429.28h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Strategy Funnel Hourly Refresh — 0.11h running (p90 0.04h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 6
  - Deploy Battleground to FTP — run 51789754500 killed at 318.0s mid-step `Checkout` — timeout problem, not churn
  - EMA Retracement Mean Reversion Scanner — run 51809520120 killed at 909.0s mid-step `Checkout repository` — timeout problem, not churn
  - Meta-Strategy Permutation Engine — run 51781331425 killed at 1823.0s mid-step `Run evolutionary genome optimization` — timeout problem, not churn
  - Polymarket Prediction Market Signals (Multi-Asset) — run 51783276604 killed at 1212.0s mid-step `Checkout repository` — timeout problem, not churn
  - Rapid Fire - NOW Scanner — run 51808198117 killed at 1209.0s mid-step `Checkout` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 9 cancelled run(s) examined (9 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 6 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 3
  - external residual (3) — the true R7 signal, investigate:
    - run 51780540424 Sports CLV Closing Capture — cancelled at 2026-12-25T11:56:28Z (branch main)
    - run 51796004476 MySQL Trading Picks Sync — cancelled at 2026-12-25T14:09:01Z (branch main)
    - run 51797648185 Consensus Outcome Tracker — cancelled at 2026-12-25T14:26:40Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - FC Sync Changelog Coalesce Gate [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **264** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
