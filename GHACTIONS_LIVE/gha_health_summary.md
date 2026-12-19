# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T04:39:43.135991+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T04:39:43.135991+00:00 → 2026-12-19T04:39:43.135991+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-19T04:38:26Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-19T04:37:16Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| Consensus Outcome Tracker | main | 2026-12-19T04:34:55Z | 0.08 | failure | yes |
| ML Battleground System F (Claws of Doom) | main | 2026-12-19T04:34:44Z | 0.08 | failure | NEVER (prune candidate if dormant) |
| Deploy Vetted Master-Picks | main | 2026-12-19T04:30:52Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| GHCOPILOT prospective paper monitor | main | 2026-12-19T04:26:52Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-19T04:25:24Z | 0.24 | failure | yes |
| Schema Drift Audit | main | 2026-12-19T04:25:30Z | 0.24 | failure | NEVER (prune candidate if dormant) |
| Enhanced ML Crypto Train & Predict | main | 2026-12-19T03:52:01Z | 0.8 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | forward-flags-populate-from-lineage | 2026-12-19T03:51:51Z | 0.8 | failure | NEVER (prune candidate if dormant) |

_(+22 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (42 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- forward observations ingest @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- EQ forward tracker (EQ-04/EQ-05) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- ETF forward tracker (ET-02/03/04/05/07) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- Schema Drift Audit @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00

- resolved: Clean Ledger v2 Rebuild → **resolved_flapping**
- resolved: KIMI_FEB172026 - Live Trading System → **resolved_flapping**
- resolved: Buy Now Analysis & Tracking → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Outcome Resolver  Validate Unresolved Picks — 3.83h running (p90 1.7h)
  - Signal Recorder — 3.0h running (p90 2.73h)
  - Update Creator News — 2.05h running (p90 3.43h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Crypto Signal Engine — run 50433453327 killed at 1801.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 301 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 15 · stack-kill: 26 · pr-close: 0 · external: 259
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 26 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (259) — the true R7 signal, investigate:
    - run 50409277295 Sports CLV Closing Capture — cancelled at 2026-12-18T23:28:52Z (branch main)
    - run 50409679780 Deploy Competition to Live Site — cancelled at 2026-12-18T23:31:31Z (branch main)
    - run 50410555078 Sports CLV Closing Capture — cancelled at 2026-12-18T23:38:49Z (branch main)
    - run 50408906541 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-18T23:46:38Z (branch main)
    - run 50411900469 Sports CLV Closing Capture — cancelled at 2026-12-18T23:48:31Z (branch main)
    - run 50409428573 Claude's Test - Portfolio Manager — cancelled at 2026-12-18T23:50:13Z (branch main)
    - run 50409375943 GHA log archive (quota-friendly) — cancelled at 2026-12-18T23:50:23Z (branch main)
    - run 50409532666 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-18T23:51:06Z (branch main)
    - run 50409801884 Winner Pattern Precursor Scanner — cancelled at 2026-12-18T23:52:57Z (branch main)
    - run 50411221998 Deploy Competition to Live Site — cancelled at 2026-12-18T23:54:59Z (branch main)
    - _(+239 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**15** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **197** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
