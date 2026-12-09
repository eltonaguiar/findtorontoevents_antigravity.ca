# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T16:44:00.888667+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T16:44:00.888667+00:00 → 2026-12-09T16:44:00.888667+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/gha-live-20261209 | 2026-12-09T16:26:32Z | 0.29 | failure | yes |
| CI Tests | fix/equity-failover-live-pnl-20261209 | 2026-12-09T16:22:58Z | 0.35 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/gha-tracker-log-capture | 2026-12-09T16:22:39Z | 0.36 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/gha-commit-budget-20261209 | 2026-12-09T16:08:04Z | 0.6 | failure | NEVER (prune candidate if dormant) |
| Deploy PHP snapshot to live site (manual) | main | 2026-12-09T15:53:24Z | 0.84 | failure | yes |
| CI Tests | fix/audit-postmerge-hybrid-repair | 2026-12-09T15:52:15Z | 0.86 | failure | NEVER (prune candidate if dormant) |
| Daily Miracle DayTrades Scan | fix/gha-tier5-20261209 | 2026-12-09T14:21:38Z | 2.37 | failure | NEVER (prune candidate if dormant) |
| Daily Picks Snapshot  Crypto, Forex & Stocks | fix/gha-tier5-20261209 | 2026-12-09T14:21:38Z | 2.37 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (101 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ buffy/gha-hygiene-20261207 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00
- CI Tests @ fix/f821-np-htf-logger-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00

- resolved: Protected Path Guard → **escalated_scheduler_dead**
- resolved: CI Tests → **resolved_flapping**
- resolved: Claude Code Gainer ML Tracker → **resolved_flapping**
- resolved: Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities → **escalated_scheduler_dead**
- resolved: DB Freshness Guardian → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 45.53h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 45.53h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 45.51h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 45.36h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - [torontoevent.net] Deploy Competition to Live Site — 0.22h running (p90 0.02h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 31 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 2 · stack-kill: 4 · pr-close: 0 · external: 25
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 4 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (25) — the true R7 signal, investigate:
    - run 48319562045 CI Tests — cancelled at 2026-12-09T14:08:21Z (branch main)
    - run 48320167897 CI Tests — cancelled at 2026-12-09T14:21:04Z (branch main)
    - run 48324141833 DB Password Leak Guard — cancelled at 2026-12-09T14:28:13Z (branch fix/gha-tier4-20261209)
    - run 48324141933 Workflow PYTHONPATH Guard — cancelled at 2026-12-09T14:28:14Z (branch fix/gha-tier4-20261209)
    - run 48324141781 guard-bare-git-add — cancelled at 2026-12-09T14:28:14Z (branch fix/gha-tier4-20261209)
    - run 48324141823 masking-policy-lint — cancelled at 2026-12-09T14:28:14Z (branch fix/gha-tier4-20261209)
    - run 48324141920 Secret Scan (M-043) — cancelled at 2026-12-09T14:28:14Z (branch fix/gha-tier4-20261209)
    - run 48324141896 Tribunal Runtime Gate — cancelled at 2026-12-09T14:28:15Z (branch fix/gha-tier4-20261209)
    - run 48325246307 CI Tests — cancelled at 2026-12-09T14:36:42Z (branch main)
    - run 48329981956 CI Tests — cancelled at 2026-12-09T14:58:15Z (branch main)
    - _(+5 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.4 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (43 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**7** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **426** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
