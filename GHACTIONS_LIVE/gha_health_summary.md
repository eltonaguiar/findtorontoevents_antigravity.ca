# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T04:44:43.064028+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T04:44:43.064028+00:00 → 2026-12-09T04:44:43.064028+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Protected Path Guard | fix/audit-dashboard-pp-price-20261209 | 2026-12-09T04:39:04Z | 0.09 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-09T04:38:42Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| DB Password Leak Guard | fix/audit-dashboard-pp-price-20261209 | 2026-12-09T04:38:51Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| ML Battleground Daily Retrain | main | 2026-12-09T04:37:30Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| GHA Skipped-Run Gate | main | 2026-12-09T04:33:08Z | 0.19 | failure | yes |
| Workflow lint (actionlint) | ci/gate-discord-notifiers | 2026-12-09T04:17:10Z | 0.46 | failure | yes |
| Workflow lint (actionlint) | perf/watchdog-cron-fix | 2026-12-09T04:16:34Z | 0.47 | failure | yes |
| CI Tests | fix/hub-forward-missing-hurdle-unknown-20261209 | 2026-12-09T04:14:54Z | 0.5 | failure | NEVER (prune candidate if dormant) |
| Rapid Fire - NOW Scanner | perf/watchdog-cron-fix | 2026-12-09T04:13:58Z | 0.51 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | perf/gha-cost-defects-20261209 | 2026-12-09T04:13:28Z | 0.52 | failure | yes |

_(+27 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (77 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ ci/gha-runtime-qa-main-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Strategy Exploration (Scheduled) @ ci/gha-runtime-qa-20261207 — cadence 24.0h, expect resolution by 2026-12-09T09:41:33.692419+00:00
- Protected Path Guard @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T13:42:38.259182+00:00
- CI Tests @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00

- resolved: Meta-Strategy Permutation Engine → **resolved_flapping**
- resolved: QA Market Validation → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 33.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 33.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 33.52h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 33.37h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Claude's Test - Portfolio Manager — run 48213070551 killed at 318.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
  - actions-failure-guardian — run 48213185342 killed at 1818.0s mid-step `Commit updated status` — timeout problem, not churn
  - panel-filename-guard — run 48217139433 killed at 306.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 47 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 7 · stack-kill: 15 · pr-close: 0 · external: 22
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 15 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (22) — the true R7 signal, investigate:
    - run 48212473377 Schedule Guard Gate — cancelled at 2026-12-09T02:22:00Z (branch main)
    - run 48212855613 CI Tests — cancelled at 2026-12-09T02:27:35Z (branch main)
    - run 48213205401 CI Tests — cancelled at 2026-12-09T02:38:32Z (branch main)
    - run 48214524639 CI Tests — cancelled at 2026-12-09T02:46:25Z (branch main)
    - run 48215644195 CI Tests — cancelled at 2026-12-09T02:52:26Z (branch main)
    - run 48216467784 CI Tests — cancelled at 2026-12-09T02:57:32Z (branch main)
    - run 48217117547 Workflow lint (actionlint) — cancelled at 2026-12-09T02:57:33Z (branch main)
    - run 48217117582 Workflow PYTHONPATH Guard — cancelled at 2026-12-09T02:57:33Z (branch main)
    - run 48217117679 guard-bare-git-add — cancelled at 2026-12-09T02:57:35Z (branch main)
    - run 48219499803 Workflow lint (actionlint) — cancelled at 2026-12-09T03:16:01Z (branch ci/fix-actionlint-and-guard-20261209)
    - _(+2 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (46 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **383** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
