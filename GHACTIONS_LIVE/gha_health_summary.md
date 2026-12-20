# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-20T16:41:56.034294+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-12T16:41:56.034294+00:00 → 2026-12-20T16:41:56.034294+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Meta-Strategy Permutation Engine | main | 2026-12-20T16:36:24Z | 0.09 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-20T16:31:05Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| Smart Picks Tracker | main | 2026-12-20T15:38:55Z | 1.05 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-20T15:15:19Z | 1.44 | failure | NEVER (prune candidate if dormant) |
| Claude Code Gainer ML Tracker | main | 2026-12-20T14:43:58Z | 1.97 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-20T12:52:53Z | 3.82 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (30 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Forex Smart Picks Scanner @ main — cadence 168.0h, expect resolution by 2027-01-01T13:40:07.617898+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00

- resolved: Quant Auditor (deep nightly) → **escalated_scheduler_dead**
- resolved: Signal Recorder → **resolved_flapping**
- resolved: Quick Guess ML Agent → **resolved_flapping**
- resolved: Hub Data Sync → **resolved_flapping**
- resolved: Forward Signal Scanner → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 309.49h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 309.49h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 309.48h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 309.33h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Master Automation Scheduler — 2.38h running (p90 1.94h)
  - Signal Integrator - Isolated Source Aggregator — 2.32h running (p90 2.11h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 335 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 29 · stack-kill: 13 · pr-close: 0 · external: 293
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 13 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (293) — the true R7 signal, investigate:
    - run 50612664671 Sports CLV Closing Capture — cancelled at 2026-12-20T10:29:39Z (branch main)
    - run 50613534578 Sports CLV Closing Capture — cancelled at 2026-12-20T10:39:06Z (branch main)
    - run 50612274458 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-20T10:45:55Z (branch main)
    - run 50614445031 Sports CLV Closing Capture — cancelled at 2026-12-20T10:48:58Z (branch main)
    - run 50612823910 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-20T10:51:21Z (branch main)
    - run 50613721261 Deploy Competition to Live Site — cancelled at 2026-12-20T10:55:24Z (branch main)
    - run 50613390181 Sustained Gainer Confluence Scanner — cancelled at 2026-12-20T10:57:38Z (branch main)
    - run 50615382858 Sports CLV Closing Capture — cancelled at 2026-12-20T10:58:05Z (branch main)
    - run 50614070665 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-20T11:07:39Z (branch main)
    - run 50614135457 Consensus Outcome Tracker — cancelled at 2026-12-20T11:08:45Z (branch main)
    - _(+273 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**17** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **170** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
