# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-27T08:53:03.414837+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-19T08:53:03.414837+00:00 → 2026-12-27T08:53:03.414837+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 77/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Branch Large File Duplicate Guard | main | 2026-12-27T08:35:27Z | 0.29 | failure | NEVER (prune candidate if dormant) |
| Secret rotation check (declared expiry) | main | 2026-12-27T08:10:47Z | 0.7 | failure | NEVER (prune candidate if dormant) |
| Update Creator News | main | 2026-12-27T07:28:41Z | 1.41 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (8 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Secret rotation check (declared expiry) @ main — cadence 24.0h, expect resolution by 2026-12-27T09:39:55.260568+00:00
- Deploy findtorontoevents.ca core site @ fix/lftp-ops-workflows-hosted — cadence 24.0h, expect resolution by 2026-12-27T09:39:55.260568+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-27T13:39:49.694164+00:00

- resolved: FINDTORONTOEVENTS.CA Database Backups → **resolved_flapping**
- resolved: Statistical Rigor Validation - Thousands of Signals → **escalated_scheduler_dead**
- resolved: Picks NOW Refresh → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 469.68h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 469.68h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 469.66h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 469.51h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - DB sync: reap temp PHP scripts — run 52071634844 killed at 609.0s mid-step `Checkout repository` — timeout problem, not churn
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 52080409741 killed at 910.0s mid-step `Checkout` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 3 cancelled run(s) examined (3 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 1
  - external residual (1) — the true R7 signal, investigate:
    - run 52064876873 Consistency Guards — cancelled at 2026-12-27T05:50:37Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Genome Price Integrity Guard [weekly] — SKIPPED(budget): latest-run probe cap reached
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - H-323 Equity Forward Driver [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **267** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
