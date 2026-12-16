# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-16T20:39:45.371712+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-08T20:39:45.371712+00:00 → 2026-12-16T20:39:45.371712+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 91/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-16T20:28:27Z | 0.19 | failure | yes |
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-16T20:24:05Z | 0.26 | failure | yes |
| CI Tests | fix/2396-crypto-basis-gate-qa-tests | 2026-12-16T17:29:54Z | 3.16 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2396-crypto-basis-fullwindow-qa | 2026-12-16T17:26:53Z | 3.21 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (31 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Deals & Freebies  Verify & Refresh @ fix/deals-verify-gates-real — cadence 168.0h, expect resolution by 2026-12-24T05:44:40.134145+00:00
- Schema Drift Audit @ main — cadence 24.0h, expect resolution by 2026-12-17T01:57:51.897218+00:00
- Strategy Exploration (Scheduled) @ main — cadence 24.0h, expect resolution by 2026-12-17T05:44:58.789453+00:00
- 2hour-challenge @ main — cadence 168.0h, expect resolution by 2026-12-29T13:48:55.403742+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-17T13:48:55.403742+00:00

- resolved: DNA Strategy Pipeline → **resolved_flapping**
- resolved: SEC EDGAR  Insider Trades & 13F Holdings → **resolved_flapping**
- resolved: Deploy Health Watchdog → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 217.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 217.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 217.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 217.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Backfill Missing Audit Trail Sources — run 49874142993 killed at 1811.0s mid-step `Run backfill for missing sources` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 10 cancelled run(s) examined (10 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 0 · stack-kill: 2 · pr-close: 0 · external: 7
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (7) — the true R7 signal, investigate:
    - run 49844113143 No stale DB passwords — cancelled at 2026-12-16T16:18:11Z (branch main)
    - run 49844113210 F821 undefined names — cancelled at 2026-12-16T16:18:11Z (branch main)
    - run 49844113104 panel-filename-guard — cancelled at 2026-12-16T16:18:12Z (branch main)
    - run 49844113222 Conflict Marker Check — cancelled at 2026-12-16T16:18:13Z (branch main)
    - run 49846250773 Conflict Marker Check — cancelled at 2026-12-16T16:28:39Z (branch fix/strategy-exploration-freshness-guard)
    - run 49846250745 Workflow lint (actionlint) — cancelled at 2026-12-16T16:28:40Z (branch fix/strategy-exploration-freshness-guard)
    - run 49847920062 Conflict Marker Check — cancelled at 2026-12-16T16:35:22Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **299** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
