# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-08T16:39:41.735314+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-30T16:39:41.735314+00:00 → 2026-12-08T16:39:41.735314+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-08T16:29:12Z | 0.17 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:24:22Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| Automated Reporting | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:09:00Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/worldclass-pipeline.yml | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:59Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/worldclass-intelligence.yml | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:59Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| KIMI_FEB172026 - Live Trading System | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:58Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Run Backtests & Deploy Dashboards | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:57Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| Claude Code Gainer ML Tracker | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:56Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| 🧠 Smart Money Intelligence | fix/gha-scheduled-failures-20261208 | 2026-12-08T16:08:56Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| github_actions in / - Update #1770754383 | main | 2026-12-08T16:08:56Z | 0.51 | failure | yes |

_(+11 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (33 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- Strategy Exploration (Scheduled) @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-08T17:39:43.471460+00:00
- CI Tests @ ci/gha-runtime-qa-main-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Strategy Exploration (Scheduled) @ ci/gha-runtime-qa-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Protected Path Guard @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T13:42:38.259182+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Discord Bot  Persistent — 5.62h running (p90 n/a)
  - Unified Audit Dashboard — 3.77h running (p90 2.64h)
  - CI Tests — 0.84h running (p90 0.22h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Claude's Test - Portfolio Manager — run 48080738399 killed at 310.0s mid-step `Fetch prior portfolio state from production` — timeout problem, not churn
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 48073818254 killed at 917.0s mid-step `Commit and push changes` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 36 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 13 · stack-kill: 2 · pr-close: 0 · external: 19
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (19) — the true R7 signal, investigate:
    - run 48072078037 Workflow lint (actionlint) — cancelled at 2026-12-08T13:37:39Z (branch main)
    - run 48073425350 No stale DB passwords — cancelled at 2026-12-08T13:45:05Z (branch main)
    - run 48073425245 panel-filename-guard — cancelled at 2026-12-08T13:45:05Z (branch main)
    - run 48073295925 Consistency Guards — cancelled at 2026-12-08T13:45:05Z (branch main)
    - run 48073425270 F821 undefined names — cancelled at 2026-12-08T13:45:06Z (branch main)
    - run 48073425395 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T13:45:17Z (branch main)
    - run 48073564333 queue probe single — cancelled at 2026-12-08T13:46:13Z (branch probe/queue-ab-20261208)
    - run 48074328634 Consistency Guards — cancelled at 2026-12-08T13:51:18Z (branch main)
    - run 48073542863 Traditional Test Portfolios (5-8) — cancelled at 2026-12-08T14:01:13Z (branch main)
    - run 48077051040 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-08T14:06:07Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.4 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (41 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **260** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
