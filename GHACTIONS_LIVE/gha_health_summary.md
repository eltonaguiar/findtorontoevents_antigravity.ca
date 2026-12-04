# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-04T16:39:43.635146+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-26T16:39:43.635146+00:00 → 2026-12-04T16:39:43.635146+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 117/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Forward Trade Tracking v2 | main | 2026-12-04T16:38:18Z | 0.02 | failure | yes |
| CI Tests | main | 2026-12-04T16:37:57Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | strategy-exploration-round2 | 2026-12-04T15:30:07Z | 1.16 | failure | NEVER (prune candidate if dormant) |
| Enhanced ML Crypto Train & Predict | main | 2026-12-04T15:25:17Z | 1.24 | failure | NEVER (prune candidate if dormant) |
| GHA Workflow Census | main | 2026-12-04T12:53:08Z | 3.78 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (19 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/qa-ledger-demoted-and-fresh-window — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ buffy/auc-fix-survivorship-20261202 — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00

- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 47347259101 killed at 917.0s mid-step `Commit and push changes` — timeout problem, not churn
  - Traditional Test Portfolios (5-8) — run 47346886883 killed at 917.0s mid-step `Commit results` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 25 cancelled run(s) examined (25 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 5 · stack-kill: 7 · pr-close: 0 · external: 11
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 7 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (11) — the true R7 signal, investigate:
    - run 47333649871 Master Automation Scheduler — cancelled at 2026-12-04T12:23:20Z (branch main)
    - run 47345841126 panel-filename-guard — cancelled at 2026-12-04T13:39:44Z (branch main)
    - run 47345940658 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T13:43:10Z (branch main)
    - run 47346471758 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T13:46:15Z (branch main)
    - run 47346982842 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T13:49:02Z (branch main)
    - run 47347842690 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T13:55:28Z (branch main)
    - run 47349526633 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T14:04:56Z (branch main)
    - run 47350117328 No stale DB passwords — cancelled at 2026-12-04T14:05:03Z (branch main)
    - run 47351259638 panel-filename-guard — cancelled at 2026-12-04T14:11:56Z (branch main)
    - run 47374575043 Master Automation Scheduler — cancelled at 2026-12-04T16:19:48Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - .github/workflows/strategy-exploration.yml @ strategy-exploration-round2 — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **211** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
