# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-08T12:43:00.643853+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-30T12:43:00.643853+00:00 → 2026-12-08T12:43:00.643853+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/f821-whole-tree-gate | 2026-12-08T12:42:00Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/workflow-lint-self-report | 2026-12-08T12:34:28Z | 0.14 | failure | NEVER (prune candidate if dormant) |
| github_actions in / - Update #1770118001 | main | 2026-12-08T12:31:00Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-08T12:30:55Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | verify/lint-empty-glob | 2026-12-08T12:29:12Z | 0.23 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (23 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ fix/forward-clock-revert-pandas — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00
- CI Tests @ fix/asset-class-crypto-mistag-producer — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00
- Strategy Exploration (Scheduled) @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-08T17:39:43.471460+00:00
- CI Tests @ ci/gha-runtime-qa-main-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - CI Tests — 0.44h running (p90 0.17h)
  - ML Battleground System F (Claws of Doom) — 0.07h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 32 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 9 · stack-kill: 11 · pr-close: 0 · external: 12
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 11 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (12) — the true R7 signal, investigate:
    - run 48057135359 panel-filename-guard — cancelled at 2026-12-08T12:12:46Z (branch main)
    - run 48057135175 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T12:12:47Z (branch main)
    - run 48057584777 Secret Scan (M-043) — cancelled at 2026-12-08T12:15:52Z (branch gate/trade-unit-definition)
    - run 48057585434 Consistency Guards — cancelled at 2026-12-08T12:16:00Z (branch gate/trade-unit-definition)
    - run 48058284431 No stale DB passwords — cancelled at 2026-12-08T12:19:01Z (branch main)
    - run 48058361646 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T12:22:04Z (branch main)
    - run 48058936561 Master Automation Scheduler — cancelled at 2026-12-08T12:23:07Z (branch main)
    - run 48059605257 Consistency Guards — cancelled at 2026-12-08T12:28:11Z (branch main)
    - run 48060007328 Workflow lint (actionlint) — cancelled at 2026-12-08T12:28:38Z (branch verify/lint-empty-glob)
    - run 48060318979 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T12:32:47Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (41 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **268** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
