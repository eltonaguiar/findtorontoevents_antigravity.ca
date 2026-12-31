# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-31T00:47:15.582132+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-23T00:47:15.582132+00:00 → 2026-12-31T00:47:15.582132+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Strategy Health Monitor | main | 2026-12-31T00:46:14Z | 0.02 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-31T00:46:16Z | 0.02 | failure | yes |
| Goldmine Tracker - Archive & Maintain | main | 2026-12-31T00:45:00Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| Strategy Funnel Hourly Refresh | main | 2026-12-31T00:44:26Z | 0.05 | failure | yes |
| strategy-hub-db-publish | main | 2026-12-31T00:42:10Z | 0.08 | failure | yes |
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-31T00:42:01Z | 0.09 | failure | NEVER (prune candidate if dormant) |
| Spike Scanner | main | 2026-12-31T00:40:59Z | 0.1 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-31T00:40:02Z | 0.12 | failure | yes |
| Daily Top-Picks Filter | main | 2026-12-31T00:39:48Z | 0.12 | failure | yes |
| Picks-Now Live PnL (hourly) | main | 2026-12-31T00:39:25Z | 0.13 | failure | yes |

_(+1 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (15 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-10T09:53:03.414837+00:00
- Full-site JS errors (live) @ chore/runner-fetch-depth-1-20261228 — cadence 168.0h, expect resolution by 2027-01-11T09:40:48.450431+00:00

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 557.58h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 557.58h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 557.56h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 557.41h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 31 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 5 · stack-kill: 20 · pr-close: 0 · external: 6
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 20 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (6) — the true R7 signal, investigate:
    - run 52856783277 F821 undefined names — cancelled at 2026-12-30T22:52:53Z (branch fix/dedup-hash-unparseable-warning-20261230)
    - run 52856783461 No stale DB passwords — cancelled at 2026-12-30T22:52:53Z (branch fix/dedup-hash-unparseable-warning-20261230)
    - run 52856783290 Tribunal Runtime Gate — cancelled at 2026-12-30T22:52:54Z (branch fix/dedup-hash-unparseable-warning-20261230)
    - run 52856783313 DB Password Leak Guard — cancelled at 2026-12-30T22:52:54Z (branch fix/dedup-hash-unparseable-warning-20261230)
    - run 52856783291 Conflict Marker Check — cancelled at 2026-12-30T22:52:54Z (branch fix/dedup-hash-unparseable-warning-20261230)
    - run 52856783317 panel-filename-guard — cancelled at 2026-12-30T22:52:55Z (branch fix/dedup-hash-unparseable-warning-20261230)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - FC Sync Changelog Coalesce Gate [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**0** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **265** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
