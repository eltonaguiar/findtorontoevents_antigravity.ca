# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-11T16:43:37.767501+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-03T16:43:37.767501+00:00 → 2026-12-11T16:43:37.767501+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/live-monitor-fail-loud | 2026-12-11T15:33:03Z | 1.18 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/analyst-tracker-empty-db-export | 2026-12-11T15:27:15Z | 1.27 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/analyst-export-guard | 2026-12-11T15:19:38Z | 1.4 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/spot-klines-coinbase-fallback | 2026-12-11T15:11:39Z | 1.53 | failure | NEVER (prune candidate if dormant) |
| No stale DB passwords | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |
| CI Tests | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |
| DB Password Leak Guard | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |
| F821 undefined names | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |
| panel-filename-guard | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |
| Secret Scan (M-043) | copilot/fix-ci-github-actions-failure-digest | 2026-12-11T14:00:52Z | 2.71 | failure | NEVER (prune candidate if dormant) |

_(+40 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (58 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2026-12-23T05:44:43.064028+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: Kalshi snapshot (sports markets cache) → **escalated_scheduler_dead**
- resolved: ALPHA ENGINE - Incubator Strategies → **escalated_scheduler_dead**
- resolved: STOCKSUNIFY2 daily-stocks sync (in-repo ledger) → **escalated_scheduler_dead**
- resolved: Incubator Pipeline  Strategy Graduation → **escalated_scheduler_dead**
- resolved: Edge stability refresh → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 93.52h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 93.52h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 93.5h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 93.35h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Continuous Improvement Monitor — run 48801315367 killed at 605.0s mid-step `Set up Python` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 59 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 5 · stack-kill: 30 · pr-close: 0 · external: 23
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 30 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (23) — the true R7 signal, investigate:
    - run 48793466618 Literal Secret Ratchet — cancelled at 2026-12-11T13:35:23Z (branch main)
    - run 48793466714 Fix Survival — cancelled at 2026-12-11T13:35:23Z (branch main)
    - run 48794058327 Conflict Marker Check — cancelled at 2026-12-11T13:38:46Z (branch fix/genome-mock-spec)
    - run 48794211540 Running Copilot cloud agent — cancelled at 2026-12-11T14:01:08Z (branch copilot/gha-audit-correction)
    - run 48797797752 Workflow PYTHONPATH Guard — cancelled at 2026-12-11T14:01:16Z (branch main)
    - run 48797797792 Literal Secret Ratchet — cancelled at 2026-12-11T14:01:17Z (branch main)
    - run 48797797779 Fix Survival — cancelled at 2026-12-11T14:01:17Z (branch main)
    - run 48800345833 Workflow lint (actionlint) — cancelled at 2026-12-11T14:15:24Z (branch main)
    - run 48800346077 Fix Survival — cancelled at 2026-12-11T14:15:25Z (branch main)
    - run 48800345844 Workflow PYTHONPATH Guard — cancelled at 2026-12-11T14:15:25Z (branch main)
    - _(+3 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.4 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DB Sync: Bi-directional User Data [daily] — SKIPPED(budget): latest-run probe cap reached
  - DB Sync: findtorontoevents.ca  torontoevent.net [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deals & Freebies  Verify & Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Decile Separation Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**7** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **340** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
