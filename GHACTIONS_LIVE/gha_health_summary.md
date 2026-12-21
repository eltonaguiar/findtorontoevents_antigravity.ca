# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T20:39:41.999145+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T20:39:41.999145+00:00 → 2026-12-21T20:39:41.999145+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Claude Gainer ML  Live Scanner | main | 2026-12-21T20:35:55Z | 0.06 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-21T20:24:55Z | 0.25 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-21T20:24:41Z | 0.25 | failure | yes |
| DB Connectivity Probe (GitHub-hosted runner) | main | 2026-12-21T20:23:58Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| Market Beating System - Crypto & Forex Priority | main | 2026-12-21T19:20:06Z | 1.33 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (40 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Protected Path Guard @ fix/outcome-upsert-forward-test-only — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00
- Protected Path Guard @ fix/quarantine-unmeasurable-mega-mutation — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00
- Protected Path Guard @ fix/picks-payload-timestamps — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: Analyst Tracker  Top 20 Crypto Analysts → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: DB Freshness Guardian → **resolved_flapping**
- resolved: ML Battleground System F (Claws of Doom) → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 337.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 337.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 337.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 337.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - Rapid Validation Engine — 4.26h running (p90 n/a)
  - Backfill Missing Audit Trail Sources — 4.03h running (p90 2.0h)
  - Signal Tracking & Validation - Beat the Market — 2.02h running (p90 0.44h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Schedule Guard Gate — run 50888726923 killed at 628.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 264 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 30 · stack-kill: 16 · pr-close: 0 · external: 217
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 16 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (217) — the true R7 signal, investigate:
    - run 50850893888 Conflict Marker Check — cancelled at 2026-12-21T16:52:12Z (branch hermes/h1-null-pnl-guard-2026-12-20)
    - run 50851544825 Workflow lint (actionlint) — cancelled at 2026-12-21T16:59:56Z (branch fix/stale-skip-worktree-workspace)
    - run 50853410818 Workflow lint (actionlint) — cancelled at 2026-12-21T17:04:54Z (branch fix/module-not-found-recover-workspace)
    - run 50853410680 Workflow PYTHONPATH Guard — cancelled at 2026-12-21T17:04:56Z (branch fix/module-not-found-recover-workspace)
    - run 50853410704 masking-policy-lint — cancelled at 2026-12-21T17:04:56Z (branch fix/module-not-found-recover-workspace)
    - run 50853410852 DB Password Leak Guard — cancelled at 2026-12-21T17:04:56Z (branch fix/module-not-found-recover-workspace)
    - run 50851946972 Sports CLV Closing Capture — cancelled at 2026-12-21T17:10:29Z (branch main)
    - run 50853450967 Deploy Competition to Live Site — cancelled at 2026-12-21T17:11:52Z (branch main)
    - run 50854623465 Sports CLV Closing Capture — cancelled at 2026-12-21T17:20:54Z (branch main)
    - run 50850646999 Claude's Test - Portfolio Manager — cancelled at 2026-12-21T17:21:19Z (branch main)
    - _(+197 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (46 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **279** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
