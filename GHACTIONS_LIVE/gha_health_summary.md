# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-02T04:47:54.830910+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-24T04:47:54.830910+00:00 → 2026-12-02T04:47:54.830910+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 125/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/bt-import-producer-auth-dedupe | 2026-12-02T03:37:44Z | 1.17 | failure | yes |
| CI Tests | fix/bt-import-summary-timeout | 2026-12-02T03:34:18Z | 1.23 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/bt-import-summary | 2026-12-02T03:33:48Z | 1.24 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/bt-import-cred-resolution | 2026-12-02T03:28:58Z | 1.32 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/malformed-report-json-reports | 2026-12-02T03:26:25Z | 1.36 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/bt-trades-marker-schema-agnostic | 2026-12-02T03:21:51Z | 1.43 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (12 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Branch Large File Duplicate Guard @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- H-002 PEAD Shadow Collector @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Algorithm Competition Refresh @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- audit3 evidence registry @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- CI Tests @ ingest-50webs-read — cadence 24.0h, expect resolution by 2026-12-03T09:49:34.278928+00:00

- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **resolved_flapping**
- resolved: DB Freshness Guardian → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 3.67h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 29 cancelled run(s) examined (29 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 6 · stack-kill: 15 · pr-close: 0 · external: 8
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 15 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (8) — the true R7 signal, investigate:
    - run 46783375060 ALPHA ENGINE - Live Autonomous Scanner — cancelled at 2026-12-02T02:38:39Z (branch main)
    - run 46798769370 DB Sync: findtorontoevents.ca  torontoevent.net — cancelled at 2026-12-02T02:56:48Z (branch main)
    - run 46799101288 DB Sync: findtorontoevents.ca  torontoevent.net — cancelled at 2026-12-02T03:01:48Z (branch main)
    - run 46799476912 CI Tests — cancelled at 2026-12-02T03:04:24Z (branch fix/bt-import-producer-auth-dedupe)
    - run 46800139550 Secret Scan (M-043) — cancelled at 2026-12-02T03:07:39Z (branch fix/fetch-movies-api-status-deploy-drift)
    - run 46802812138 Backtest Trades Import (scheduled) — cancelled at 2026-12-02T03:32:34Z (branch main)
    - run 46810157381 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-02T04:33:12Z (branch main)
    - run 46810016573 QA Market Validation — cancelled at 2026-12-02T04:44:29Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (36 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **358** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
