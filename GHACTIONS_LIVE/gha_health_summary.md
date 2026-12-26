# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-26T04:39:51.563254+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-18T04:39:51.563254+00:00 → 2026-12-26T04:39:51.563254+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 91/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-26T04:27:08Z | 0.21 | failure | yes |
| Overnight Mutations | main | 2026-12-26T03:55:26Z | 0.74 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | main | 2026-12-26T03:08:10Z | 1.53 | failure | NEVER (prune candidate if dormant) |
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-26T02:27:49Z | 2.2 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (49 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ fix/db-sync-verify-retry-and-stale-tmp — cadence 24.0h, expect resolution by 2026-12-26T13:41:03.369971+00:00
- Auto-Shutdown Source Monitor @ feat/monitor-diagnosis — cadence 24.0h, expect resolution by 2026-12-26T17:39:41.250950+00:00
- CI Tests @ fix/db-sync-412-refusal — cadence 24.0h, expect resolution by 2026-12-26T21:39:37.546857+00:00

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 441.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 441.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 441.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 441.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 10 cancelled run(s) examined (10 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 10
  - external residual (10) — the true R7 signal, investigate:
    - run 51865946753 Conflict Marker Check — cancelled at 2026-12-25T23:43:24Z (branch main)
    - run 51872152042 masking-policy-lint — cancelled at 2026-12-26T00:39:50Z (branch fix/db-sync-partial-export-guard)
    - run 51872152053 DB Password Leak Guard — cancelled at 2026-12-26T00:39:50Z (branch fix/db-sync-partial-export-guard)
    - run 51872152057 Workflow PYTHONPATH Guard — cancelled at 2026-12-26T00:39:50Z (branch fix/db-sync-partial-export-guard)
    - run 51872152068 Workflow lint (actionlint) — cancelled at 2026-12-26T00:39:51Z (branch fix/db-sync-partial-export-guard)
    - run 51872152086 Conflict Marker Check — cancelled at 2026-12-26T00:39:51Z (branch fix/db-sync-partial-export-guard)
    - run 51872152027 No stale DB passwords — cancelled at 2026-12-26T00:39:51Z (branch fix/db-sync-partial-export-guard)
    - run 51872152089 F821 undefined names — cancelled at 2026-12-26T00:39:52Z (branch fix/db-sync-partial-export-guard)
    - run 51870649574 CI Tests — cancelled at 2026-12-26T00:57:23Z (branch fix/2774-alpha-engine-live-write-masks)
    - run 51896068583 Consistency Guards — cancelled at 2026-12-26T04:22:05Z (branch research/registry-live-lab-h205-h212)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - FC Sync Changelog Coalesce Gate [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **286** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
