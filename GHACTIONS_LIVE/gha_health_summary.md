# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-05T08:39:02.970808+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-27T08:39:02.970808+00:00 → 2026-12-05T08:39:02.970808+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 73/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-05T08:38:18Z | 0.01 | failure | yes |
| Sidecar Status Markdown Update | main | 2026-12-05T08:38:09Z | 0.01 | failure | yes |
| Mega Mutation Live Tracker | main | 2026-12-05T08:38:07Z | 0.02 | failure | yes |
| Copy Trader Forward Test | main | 2026-12-05T08:37:23Z | 0.03 | failure | yes |
| Rapid Fire - NOW Scanner | main | 2026-12-05T08:37:20Z | 0.03 | failure | yes |
| Consensus Outcome Tracker | main | 2026-12-05T08:37:25Z | 0.03 | failure | yes |
| Signal Recorder | main | 2026-12-05T08:37:09Z | 0.03 | failure | yes |
| Coinglass DNA Scanner | main | 2026-12-05T08:37:21Z | 0.03 | failure | yes |
| KIMI_FEB172026 - Live Trading System | main | 2026-12-05T08:36:39Z | 0.04 | failure | yes |
| Polymarket Prediction Market Signals (Multi-Asset) | main | 2026-12-05T08:36:26Z | 0.04 | failure | yes |

_(+40 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (65 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- Validation Gates (P0.0h) @ investigate-litellm-port-conflict — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ fix/gha-commit-contention-and-silent-failures — cadence 24.0h, expect resolution by 2026-12-06T05:39:37.511403+00:00

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 5.25h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - [torontoevent.net] Deploy Competition to Live Site — run 47478626691 killed at 1818.0s mid-step `Deploy competition files to torontoevent.net via FTP` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 3 cancelled run(s) examined (3 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 2
  - external residual (2) — the true R7 signal, investigate:
    - run 47473862235 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T03:36:24Z (branch main)
    - run 47498465294 Master Automation Scheduler — cancelled at 2026-12-05T08:19:19Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Strategy Genome Evolution [weekly] — SKIPPED(budget): latest-run probe cap reached
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **163** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
