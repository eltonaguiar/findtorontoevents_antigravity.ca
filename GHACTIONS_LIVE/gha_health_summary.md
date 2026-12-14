# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-14T01:02:59.397442+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-06T01:02:59.397442+00:00 → 2026-12-14T01:02:59.397442+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Sports CLV Closing Capture | main | 2026-12-14T01:01:19Z | 0.03 | failure | yes |
| CI Tests | main | 2026-12-14T00:59:03Z | 0.07 | failure | yes |
| Workflow lint (actionlint) | main | 2026-12-13T23:54:18Z | 1.14 | failure | yes |
| Workflow lint (actionlint) | fix/smart-picks-fail-closed | 2026-12-13T23:39:54Z | 1.38 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/audit4-page-deploy-retry-failfast | 2026-12-13T23:38:27Z | 1.41 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/audit4-page-deploy-retry-failfast | 2026-12-13T23:31:59Z | 1.52 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/sports-clv-skipped-gate-20261213 | 2026-12-13T23:06:33Z | 1.94 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/sports-clv-budget-and-docs-20261213 | 2026-12-13T23:04:51Z | 1.97 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/sports-clv-capture-evidence-20261213 | 2026-12-13T22:59:24Z | 2.06 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/sports-clv-skipped-gate-20261213 | 2026-12-13T22:58:29Z | 2.08 | failure | NEVER (prune candidate if dormant) |

_(+4 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (24 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Deploy Rise of the Claw Dashboard → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 149.84h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 149.84h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 149.83h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 149.68h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 33 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 5 · stack-kill: 13 · pr-close: 0 · external: 15
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 13 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (15) — the true R7 signal, investigate:
    - run 49170631354 Workflow lint (actionlint) — cancelled at 2026-12-13T22:10:09Z (branch main)
    - run 49170631445 Workflow PYTHONPATH Guard — cancelled at 2026-12-13T22:10:09Z (branch main)
    - run 49170631480 Fix Survival — cancelled at 2026-12-13T22:10:09Z (branch main)
    - run 49170631319 Literal Secret Ratchet — cancelled at 2026-12-13T22:10:09Z (branch main)
    - run 49170631358 No stale DB passwords — cancelled at 2026-12-13T22:10:10Z (branch main)
    - run 49170631348 Conflict Marker Check — cancelled at 2026-12-13T22:10:10Z (branch main)
    - run 49170631413 F821 undefined names — cancelled at 2026-12-13T22:10:10Z (branch main)
    - run 49173087552 F821 undefined names — cancelled at 2026-12-13T22:34:37Z (branch eq-mr3d-prereg-20261213)
    - run 49173087536 Consistency Guards — cancelled at 2026-12-13T22:34:38Z (branch eq-mr3d-prereg-20261213)
    - run 49173676001 Conflict Marker Check — cancelled at 2026-12-13T22:38:43Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **334** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
