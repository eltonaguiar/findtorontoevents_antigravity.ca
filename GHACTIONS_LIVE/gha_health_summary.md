# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-25T04:39:33.259370+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-17T04:39:33.259370+00:00 → 2026-12-25T04:39:33.259370+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 111/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Deploy FC API Hotfix (3 domains) | main | 2026-12-25T04:27:05Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Deploy Live Monitor APIs | main | 2026-12-25T04:26:56Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Ops - FTP fetch one file (read-only) | main | 2026-12-25T04:25:57Z | 0.23 | failure | yes |
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-25T04:05:56Z | 0.56 | failure | NEVER (prune candidate if dormant) |
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-25T01:26:18Z | 3.22 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| DB sync: reap temp PHP scripts | main | 10/15 | Reap *** mirror root | infra 0 / bug 2 |

**R2 monitor-next-run (49 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ fix/db-sync-verify-retry-and-stale-tmp — cadence 24.0h, expect resolution by 2026-12-26T13:41:03.369971+00:00
- SEC EDGAR  Insider Trades & 13F Holdings @ main — cadence 168.0h, expect resolution by 2027-01-07T17:39:41.250950+00:00

- resolved: Statistical Rigor Validation - Thousands of Signals → **escalated_still_broken**
- resolved: Run Backtests & Deploy Dashboards → **resolved_flapping**
- resolved: Deploy FindCryptoPairs to FTP → **resolved_flapping**
- resolved: DB sync: reap temp PHP scripts → **resolved_flapping**
- resolved: Deploy Battleground to FTP → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 417.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 417.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 417.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 417.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 19 cancelled run(s) examined (19 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 9 · stack-kill: 0 · pr-close: 0 · external: 10
  - external residual (10) — the true R7 signal, investigate:
    - run 51695748214 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-25T01:11:52Z (branch main)
    - run 51704420279 panel-filename-guard — cancelled at 2026-12-25T01:48:37Z (branch main)
    - run 51704420298 No stale DB passwords — cancelled at 2026-12-25T01:48:39Z (branch main)
    - run 51704420304 F821 undefined names — cancelled at 2026-12-25T01:48:39Z (branch main)
    - run 51704420229 Conflict Marker Check — cancelled at 2026-12-25T01:48:40Z (branch main)
    - run 51701420937 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-25T02:01:13Z (branch main)
    - run 51709447198 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-25T03:07:48Z (branch main)
    - run 51720099722 Conflict Marker Check — cancelled at 2026-12-25T03:52:21Z (branch main)
    - run 51717039383 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-25T04:01:41Z (branch main)
    - run 51724508000 Conflict Marker Check — cancelled at 2026-12-25T04:28:13Z (branch eltonaguiar/h148-probe2-tmp)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **314** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
