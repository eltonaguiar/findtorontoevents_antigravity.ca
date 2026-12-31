# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-31T04:39:32.257472+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-23T04:39:32.257472+00:00 → 2026-12-31T04:39:32.257472+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 121/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-31T04:38:29Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| Strategy Health Monitor | main | 2026-12-31T04:38:04Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| Update Creator News | main | 2026-12-31T04:37:01Z | 0.04 | failure | yes |
| QA Market Validation | main | 2026-12-31T04:36:50Z | 0.05 | failure | yes |
| Strategy Funnel Hourly Refresh | main | 2026-12-31T04:35:24Z | 0.07 | failure | yes |
| Deploy Health Watchdog | main | 2026-12-31T04:32:26Z | 0.12 | failure | yes |
| MySQL Stale OPEN Picks Resolver | main | 2026-12-31T04:31:16Z | 0.14 | failure | NEVER (prune candidate if dormant) |
| strategy-hub-db-publish | main | 2026-12-31T04:31:24Z | 0.14 | failure | yes |
| Spike Scanner | main | 2026-12-31T04:30:15Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Sports CLV Closing Capture | main | 2026-12-31T04:30:13Z | 0.16 | failure | yes |

_(+23 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (37 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-10T09:53:03.414837+00:00
- Full-site JS errors (live) @ chore/runner-fetch-depth-1-20261228 — cadence 168.0h, expect resolution by 2027-01-11T09:40:48.450431+00:00

- resolved: Strategy Funnel Hourly Refresh → **escalated_still_broken**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**
- resolved: Picks-Now Live PnL (hourly) → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 561.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 561.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 561.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 561.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - [torontoevent.net] Rapid Validation Engine — 0.21h running (p90 0.02h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 25 cancelled run(s) examined (25 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 5 · stack-kill: 20 · pr-close: 0 · external: 0
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 20 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual: _none — every cancel matches a known mechanic (timeout / eviction / stack-kill / pr-close)._
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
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
  - Sign-Coherence Gate @ main — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **207** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
