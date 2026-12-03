# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-03T16:46:16.641149+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-25T16:46:16.641149+00:00 → 2026-12-03T16:46:16.641149+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 79/300 calls used

## 1. BROKEN NOW (action required)

_None — no workflow is failed with no subsequent success in window._

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (11 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/bt-import-producer-auth-dedupe — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary-timeout — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-cred-resolution — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-trades-marker-schema-agnostic — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00

- resolved: Validation Gates (P0.0h) → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 5.39h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 6 cancelled run(s) examined (6 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 6
  - external residual (6) — the true R7 signal, investigate:
    - run 47106351298 Master Automation Scheduler — cancelled at 2026-12-03T12:30:51Z (branch main)
    - run 47132586421 CI Tests — cancelled at 2026-12-03T15:04:00Z (branch deepseek/h02-paired-excess-20261203)
    - run 47133987073 CI Tests — cancelled at 2026-12-03T15:07:19Z (branch deepseek/h02-paired-excess-20261203)
    - run 47134642429 CI Tests — cancelled at 2026-12-03T15:15:15Z (branch deepseek/h02-paired-excess-20261203)
    - run 47136245703 CI Tests — cancelled at 2026-12-03T15:21:26Z (branch deepseek/h02-paired-excess-20261203)
    - run 47150328842 Master Automation Scheduler — cancelled at 2026-12-03T16:25:31Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **225** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
