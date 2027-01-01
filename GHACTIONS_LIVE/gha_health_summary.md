# GHA Health Summary (R1-R12)

- **Generated:** 2027-01-01T00:52:24.264067+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-24T00:52:24.264067+00:00 → 2027-01-01T00:52:24.264067+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 75/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2027-01-01T00:51:14Z | 0.02 | failure | yes |
| Statistical Rigor Validation - Thousands of Signals | main | 2027-01-01T00:48:29Z | 0.07 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2027-01-01T00:45:32Z | 0.11 | failure | yes |
| Unified Audit Dashboard | main | 2026-12-31T22:17:50Z | 2.58 | failure | NEVER (prune candidate if dormant) |
| Populate alpha_macro Daily | main | 2026-12-31T21:53:31Z | 2.98 | failure | NEVER (prune candidate if dormant) |
| crypto-ohlcv refresh | main | 2026-12-31T21:53:13Z | 2.99 | failure | NEVER (prune candidate if dormant) |
| World-Class Algorithm Pipeline | main | 2026-12-31T21:24:40Z | 3.46 | failure | NEVER (prune candidate if dormant) |
| Strategy Health Monitor | main | 2026-12-31T21:24:17Z | 3.47 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Deploy Health Watchdog | main | 8/15 | Probe endpoints and secret timestamps | infra 0 / bug 2 |
| Meme Coin Scanner v2  Fixed & Monitored | main | 5/15 | Scan meme coins | infra 0 / bug 2 |

**R2 monitor-next-run (39 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-10T09:53:03.414837+00:00
- Full-site JS errors (live) @ chore/runner-fetch-depth-1-20261228 — cadence 168.0h, expect resolution by 2027-01-11T09:40:48.450431+00:00
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2027-01-01T05:40:06.563458+00:00
- Secret rotation check (declared expiry) @ main — cadence 24.0h, expect resolution by 2027-01-01T13:41:18.957938+00:00

- resolved: Backfill Missing Audit Trail Sources → **resolved_flapping**
- resolved: Goldmine Tracker - Archive & Maintain → **resolved_flapping**
- resolved: Spike Scanner → **resolved_flapping**
- resolved: Daily Top-Picks Filter → **resolved_flapping**
- resolved: Rapid Validation Engine → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 581.67h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 581.67h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 581.65h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 581.5h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Strategy Health Monitor — 0.03h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 0 cancelled run(s) examined (0 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 0
  - external residual: _none — every cancel matches a known mechanic (timeout / eviction / stack-kill / pr-close)._
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - F821 undefined names [daily] — SKIPPED(budget): latest-run probe cap reached
  - FC Sync Changelog Coalesce Gate [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**21** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **184** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
