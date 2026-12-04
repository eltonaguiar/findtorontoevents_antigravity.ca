# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-04T20:39:43.785142+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-26T20:39:43.785142+00:00 → 2026-12-04T20:39:43.785142+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 95/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Enhanced ML Crypto Train & Predict | main | 2026-12-04T19:25:04Z | 1.24 | failure | NEVER (prune candidate if dormant) |
| GHA Workflow Census | main | 2026-12-04T18:53:03Z | 1.78 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-04T18:52:47Z | 1.78 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-04T18:00:50Z | 2.65 | failure | NEVER (prune candidate if dormant) |
| Unified Audit Dashboard | (none) | 2026-12-04T17:29:08Z | 3.18 | failure | NEVER (prune candidate if dormant) |
| CI Tests | copilot/hub-audit-d3cc | 2026-12-04T16:59:53Z | 3.66 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/strategy-exploration.yml | strategy-exploration-round2 | 2026-12-04T16:51:31Z | 3.8 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | strategy-exploration-round2 | 2026-12-04T15:30:07Z | 5.16 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (21 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/qa-ledger-demoted-and-fresh-window — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ buffy/auc-fix-survivorship-20261202 — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00

- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Discord Bot  Persistent — 4.63h running (p90 n/a)
  - Branch Large File Duplicate Guard — 3.18h running (p90 0.08h)
  - Branch Large File Duplicate Guard — 3.18h running (p90 0.08h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Audit Frontend Manifest — run 47387474910 killed at 619.0s mid-step `Commit refreshed manifest if changed` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 8 · stack-kill: 1 · pr-close: 0 · external: 4
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 1 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (4) — the true R7 signal, investigate:
    - run 47374575043 Master Automation Scheduler — cancelled at 2026-12-04T16:19:48Z (branch main)
    - run 47376661863 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T16:33:03Z (branch main)
    - run 47380651120 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T16:55:46Z (branch main)
    - run 47417086590 Master Automation Scheduler — cancelled at 2026-12-04T20:17:46Z (branch main)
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
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **208** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
