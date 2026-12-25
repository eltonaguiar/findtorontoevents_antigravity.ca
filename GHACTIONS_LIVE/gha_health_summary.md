# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-25T08:39:55.260568+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-17T08:39:55.260568+00:00 → 2026-12-25T08:39:55.260568+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 93/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Auto-Shutdown Source Monitor | main | 2026-12-25T08:28:02Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| Secret rotation check (declared expiry) | main | 2026-12-25T08:26:49Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-25T07:58:35Z | 0.69 | failure | NEVER (prune candidate if dormant) |
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-25T07:54:37Z | 0.76 | failure | NEVER (prune candidate if dormant) |
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-25T06:54:47Z | 1.75 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/lftp-ops-workflows-hosted | 2026-12-25T06:15:29Z | 2.41 | failure | NEVER (prune candidate if dormant) |
| Ops - retire oversized docroot files (dry-run by default) | fix/lftp-ops-workflows-hosted | 2026-12-25T06:14:11Z | 2.43 | failure | NEVER (prune candidate if dormant) |
| Deploy findtorontoevents.ca core site | fix/lftp-ops-workflows-hosted | 2026-12-25T06:14:10Z | 2.43 | failure | NEVER (prune candidate if dormant) |
| Ops - htaccess audit (read-only) | fix/lftp-ops-workflows-hosted | 2026-12-25T06:14:09Z | 2.43 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Sports CLV Closing Capture | main | 8/15 | Assert rows in the last 25h | infra 0 / bug 2 |

**R2 monitor-next-run (49 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ fix/db-sync-verify-retry-and-stale-tmp — cadence 24.0h, expect resolution by 2026-12-26T13:41:03.369971+00:00
- SEC EDGAR  Insider Trades & 13F Holdings @ main — cadence 168.0h, expect resolution by 2027-01-07T17:39:41.250950+00:00

- resolved: Deploy FC API Hotfix (3 domains) → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 421.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 421.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 421.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 421.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - DB Sync: findtorontoevents.ca  torontoevent.net — 0.29h running (p90 0.11h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Smart Picks Tracker — run 51738963306 killed at 610.0s mid-step `Run actions/checkout@v7` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 10 cancelled run(s) examined (10 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 2 · stack-kill: 6 · pr-close: 0 · external: 1
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 6 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (1) — the true R7 signal, investigate:
    - run 51724508000 Conflict Marker Check — cancelled at 2026-12-25T04:28:13Z (branch eltonaguiar/h148-probe2-tmp)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Strategy Genome Evolution [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Genome Price Integrity Guard [weekly] — SKIPPED(budget): latest-run probe cap reached
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **334** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
