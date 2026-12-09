# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T20:42:03.631434+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T20:42:03.631434+00:00 → 2026-12-09T20:42:03.631434+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 119/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/gha-tracker-log-capture | 2026-12-09T18:04:36Z | 2.62 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/reland-1810-hybrid-repair | 2026-12-09T17:32:29Z | 3.16 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | dedup-approach-upload | 2026-12-09T17:08:03Z | 3.57 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (95 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ fix/f821-np-htf-logger-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ fix/f821-pd-import-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ kanban/t_0e9d498d-prereg-bar-registry — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00

- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Claude Code Gainer ML Tracker → **resolved_flapping**
- resolved: Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 49.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 49.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 49.48h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 49.33h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - actions-failure-guardian — run 48366725179 killed at 1806.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 24 cancelled run(s) examined (24 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 1 · stack-kill: 7 · pr-close: 0 · external: 15
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 7 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (15) — the true R7 signal, investigate:
    - run 48353368127 CI Tests — cancelled at 2026-12-09T16:53:55Z (branch main)
    - run 48354767434 Workflow lint (actionlint) — cancelled at 2026-12-09T16:53:57Z (branch main)
    - run 48354840816 CI Tests — cancelled at 2026-12-09T17:04:53Z (branch main)
    - run 48357003162 CI Tests — cancelled at 2026-12-09T17:13:41Z (branch main)
    - run 48358856930 CI Tests — cancelled at 2026-12-09T17:15:05Z (branch main)
    - run 48359255438 CI Tests — cancelled at 2026-12-09T17:33:24Z (branch main)
    - run 48362854025 CI Tests — cancelled at 2026-12-09T17:40:43Z (branch main)
    - run 48364496101 CI Tests — cancelled at 2026-12-09T17:46:25Z (branch main)
    - run 48367229876 Workflow PYTHONPATH Guard — cancelled at 2026-12-09T17:54:05Z (branch main)
    - run 48367230172 Workflow lint (actionlint) — cancelled at 2026-12-09T17:54:06Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (43 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **300** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
