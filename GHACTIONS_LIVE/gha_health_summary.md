# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-08T08:40:02.033092+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-30T08:40:02.033092+00:00 → 2026-12-08T08:40:02.033092+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| gha-summary-report | main | 2026-12-08T08:30:06Z | 0.17 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | main | 2026-12-08T08:27:55Z | 0.2 | failure | yes |
| Weekly Exhaustive Stock Simulation | main | 2026-12-08T07:52:19Z | 0.8 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/f821-np-htf-logger-2026-12-08 | 2026-12-08T07:27:36Z | 1.21 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/f821-np-htf-logger-2026-12-08 | 2026-12-08T07:18:37Z | 1.36 | failure | yes |
| CI Tests | fix/f821-pd-import-2026-12-08 | 2026-12-08T07:10:55Z | 1.49 | failure | NEVER (prune candidate if dormant) |
| CI Tests | kanban/t_0e9d498d-prereg-bar-registry | 2026-12-08T07:08:11Z | 1.53 | failure | NEVER (prune candidate if dormant) |
| github_actions in / - Update #1769069588 | main | 2026-12-08T07:04:43Z | 1.59 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/copy-trader-bx-picks-nameerror | 2026-12-08T06:58:26Z | 1.69 | failure | NEVER (prune candidate if dormant) |
| Protected Path Guard | kanban/t_0e9d498d-prereg-bar-registry | 2026-12-08T06:57:22Z | 1.71 | failure | NEVER (prune candidate if dormant) |

_(+5 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (23 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ fix/asset-class-label-normalization — cadence 24.0h, expect resolution by 2026-12-08T09:39:39.944223+00:00
- CI Tests @ buffy/hub-grounding-review-20261206 — cadence 24.0h, expect resolution by 2026-12-08T09:39:39.944223+00:00
- CI Tests @ fix/forward-clock-revert-pandas — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00
- CI Tests @ fix/asset-class-crypto-mistag-producer — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00

- resolved: Unified Audit Dashboard → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 3.33h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - MOMENTUM TRACKER - Real-Time Gainer Scanner — run 47997734995 killed at 620.0s mid-step `Commit results` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 85 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 17 · stack-kill: 14 · pr-close: 0 · external: 53
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 14 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (53) — the true R7 signal, investigate:
    - run 47998550971 Consistency Guards — cancelled at 2026-12-08T06:00:45Z (branch main)
    - run 47998224278 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T06:00:56Z (branch main)
    - run 47998894658 No stale DB passwords — cancelled at 2026-12-08T06:02:21Z (branch main)
    - run 47998922124 Consistency Guards — cancelled at 2026-12-08T06:03:27Z (branch main)
    - run 48000427009 guard-bare-git-add — cancelled at 2026-12-08T06:14:13Z (branch main)
    - run 47999446495 Unified Audit Dashboard — cancelled at 2026-12-08T06:25:04Z (branch main)
    - run 48003982280 Consistency Guards — cancelled at 2026-12-08T06:40:21Z (branch main)
    - run 48004813024 panel-filename-guard — cancelled at 2026-12-08T06:45:50Z (branch fix/f821-pd-import-2026-12-08)
    - run 48004813105 Conflict Marker Check — cancelled at 2026-12-08T06:45:50Z (branch fix/f821-pd-import-2026-12-08)
    - run 48004812790 DB Password Leak Guard — cancelled at 2026-12-08T06:45:50Z (branch fix/f821-pd-import-2026-12-08)
    - _(+33 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (41 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**11** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **317** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
