# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-07T12:42:38.259182+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-29T12:42:38.259182+00:00 → 2026-12-07T12:42:38.259182+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 97/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Protected Path Guard | review/picks-methodology-2026-12-06 | 2026-12-07T12:16:15Z | 0.44 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (25 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- .github/workflows/strategy-exploration.yml @ port/findtorontoevents-ca-useful — cadence 24.0h, expect resolution by 2026-12-07T13:40:03.695978+00:00
- .github/workflows/strategy-exploration.yml @ port/stocksunify2-into-main — cadence 24.0h, expect resolution by 2026-12-07T13:40:03.695978+00:00
- .github/workflows/strategy-exploration.yml @ port/clawsofdoom-useful — cadence 24.0h, expect resolution by 2026-12-07T13:40:03.695978+00:00
- .github/workflows/strategy-exploration.yml @ feat/consult-qwen4-provider-20261205 — cadence 24.0h, expect resolution by 2026-12-07T13:40:03.695978+00:00

- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: guard-bare-git-add → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 15 cancelled run(s) examined (15 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 3 · stack-kill: 0 · pr-close: 0 · external: 12
  - external residual (12) — the true R7 signal, investigate:
    - run 47779949598 Master Automation Scheduler — cancelled at 2026-12-07T08:24:03Z (branch main)
    - run 47782117818 Validation Gates (P0.0h) — cancelled at 2026-12-07T08:43:20Z (branch gha-runtime-qa-batch2-20261207)
    - run 47782117763 CI Tests — cancelled at 2026-12-07T08:43:21Z (branch gha-runtime-qa-batch2-20261207)
    - run 47794261836 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T09:55:42Z (branch main)
    - run 47802365407 Protected Path Guard — cancelled at 2026-12-07T10:39:56Z (branch main)
    - run 47802365394 No stale DB passwords — cancelled at 2026-12-07T10:39:56Z (branch main)
    - run 47801863558 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T10:40:04Z (branch main)
    - run 47802365328 panel-filename-guard — cancelled at 2026-12-07T10:40:28Z (branch main)
    - run 47812964087 Protected Path Guard — cancelled at 2026-12-07T11:44:00Z (branch main)
    - run 47816531021 Verification Tests — cancelled at 2026-12-07T12:06:53Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **258** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
