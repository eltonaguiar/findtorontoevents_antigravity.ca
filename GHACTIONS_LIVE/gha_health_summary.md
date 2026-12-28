# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-28T08:40:48.450431+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-20T08:40:48.450431+00:00 → 2026-12-28T08:40:48.450431+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 79/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Auto-Shutdown Source Monitor | main | 2026-12-28T08:31:35Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Full-site JS errors (live) | main | 2026-12-28T08:01:53Z | 0.65 | failure | yes |
| Secret rotation check (declared expiry) | main | 2026-12-28T07:54:38Z | 0.77 | failure | NEVER (prune candidate if dormant) |
| Full-site JS errors (live) | chore/runner-fetch-depth-1-20261228 | 2026-12-28T07:15:49Z | 1.42 | failure | NEVER (prune candidate if dormant) |
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-28T06:54:53Z | 1.77 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (11 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-10T09:53:03.414837+00:00
- CI Tests @ fix/strategy-exploration-fx-tail — cadence 24.0h, expect resolution by 2026-12-29T17:39:46.022237+00:00

- resolved: Schema Drift Audit → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 493.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 493.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 493.46h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 493.31h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - LuxAlgo Signal Generator — run 52233642361 killed at 911.0s mid-step `Checkout` — timeout problem, not churn
  - Missed Opportunity Analyzer Hourly Self-Improvement — run 52224633112 killed at 490.0s mid-step `Checkout` — timeout problem, not churn
  - Recommended Portfolio Generator — run 52226311986 killed at 610.0s mid-step `Checkout repository` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 4 cancelled run(s) examined (4 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 1 · stack-kill: 0 · pr-close: 0 · external: 0
  - external residual: _none — every cancel matches a known mechanic (timeout / eviction / stack-kill / pr-close)._
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.9 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - macd_rsi_m048 Shadow Generator [daily] — SKIPPED(budget): latest-run probe cap reached
  - Master-Picks Health Score [daily] — SKIPPED(budget): latest-run probe cap reached
  - Mercury 2  Weekly Retrain [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ML Feedback Retrain  Learn from Closed Trades [daily] — SKIPPED(budget): latest-run probe cap reached
  - ML Gatekeeper Train A/B (Phase D) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ML Monthly Full Retrain [monthly] — SKIPPED(budget): latest-run probe cap reached
  - Model Picks Emission (finpredict-v4 tactical allocation) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **292** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
