# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-24T12:41:03.369971+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-16T12:41:03.369971+00:00 → 2026-12-24T12:41:03.369971+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 115/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Update Creator News | main | 2026-12-24T12:38:43Z | 0.04 | failure | yes |
| Meta-Strategy Permutation Engine | main | 2026-12-24T12:38:38Z | 0.04 | failure | yes |
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-24T12:38:15Z | 0.05 | failure | NEVER (prune candidate if dormant) |
| Sidecar Status Markdown Update | main | 2026-12-24T12:36:50Z | 0.07 | failure | NEVER (prune candidate if dormant) |
| Deploy Health Watchdog | main | 2026-12-24T12:34:32Z | 0.11 | failure | yes |
| Rapid Validation Engine | main | 2026-12-24T12:28:36Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Crypto Winner Scanner  Auto Scan | main | 2026-12-24T12:28:16Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| DB Sync: findtorontoevents.ca  torontoevent.net | fix/db-sync-verify-retry-and-stale-tmp | 2026-12-24T12:11:50Z | 0.49 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-24T11:25:09Z | 1.27 | failure | NEVER (prune candidate if dormant) |
| Signal Quality Monitor | fix/sqm-created-at-column | 2026-12-24T08:51:56Z | 3.82 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (13 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-24T17:53:18.727011+00:00
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-25T01:49:11.113965+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- Alpha Engine  Daily Picks @ main — cadence 168.0h, expect resolution by 2027-01-07T01:48:18.437464+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00

- resolved: Signal Quality Monitor → **resolved_flapping**
- resolved: Deploy Rise of the Claw Dashboard → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 401.48h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 401.48h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 401.46h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 401.31h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - actions-failure-guardian · schedule · ab2127af020c59cdf9484a7de41b5f6ac175aa81 — 0.23h running (p90 0.07h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Meta-Strategy Permutation Engine — run 51580026348 killed at 1822.0s mid-step `Run evolutionary genome optimization` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 22 cancelled run(s) examined (22 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 1 · stack-kill: 8 · pr-close: 0 · external: 12
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 8 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (12) — the true R7 signal, investigate:
    - run 51549821610 Proven Strategies Scanner — cancelled at 2026-12-24T09:02:01Z (branch main)
    - run 51560684437 No stale DB passwords — cancelled at 2026-12-24T09:58:54Z (branch fix/auto-shutdown-mdd-bounded-equity)
    - run 51560684622 DB Password Leak Guard — cancelled at 2026-12-24T09:58:55Z (branch fix/auto-shutdown-mdd-bounded-equity)
    - run 51560684635 F821 undefined names — cancelled at 2026-12-24T09:58:56Z (branch fix/auto-shutdown-mdd-bounded-equity)
    - run 51560684528 panel-filename-guard — cancelled at 2026-12-24T09:58:56Z (branch fix/auto-shutdown-mdd-bounded-equity)
    - run 51572206739 F821 undefined names — cancelled at 2026-12-24T11:08:24Z (branch main)
    - run 51572207173 No stale DB passwords — cancelled at 2026-12-24T11:08:24Z (branch main)
    - run 51572207183 Literal Secret Ratchet — cancelled at 2026-12-24T11:08:24Z (branch main)
    - run 51572206759 Workflow PYTHONPATH Guard — cancelled at 2026-12-24T11:08:24Z (branch main)
    - run 51572206769 Workflow lint (actionlint) — cancelled at 2026-12-24T11:08:24Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (47 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**0** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **360** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
