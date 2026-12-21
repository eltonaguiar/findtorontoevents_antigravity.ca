# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T08:40:30.126979+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T08:40:30.126979+00:00 → 2026-12-21T08:40:30.126979+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-21T08:34:28Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-21T08:31:03Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Daily Feed Summary | main | 2026-12-21T08:14:16Z | 0.44 | failure | NEVER (prune candidate if dormant) |
| MySQL Stale OPEN Picks Resolver | main | 2026-12-21T08:14:11Z | 0.44 | failure | NEVER (prune candidate if dormant) |
| OBI Hourly Snapshot | main | 2026-12-21T08:00:40Z | 0.66 | failure | NEVER (prune candidate if dormant) |
| Mutation Lab  Strategy Evolution Pipeline | main | 2026-12-21T08:00:19Z | 0.67 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-21T07:57:03Z | 0.72 | failure | NEVER (prune candidate if dormant) |
| GHA log archive (quota-friendly) | main | 2026-12-21T07:57:27Z | 0.72 | failure | yes |
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-21T07:57:16Z | 0.72 | failure | NEVER (prune candidate if dormant) |
| Signal Recorder | main | 2026-12-21T07:52:58Z | 0.79 | failure | NEVER (prune candidate if dormant) |

_(+25 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (58 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Forex Smart Picks Scanner @ main — cadence 168.0h, expect resolution by 2027-01-01T13:40:07.617898+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00

- resolved: Sign-Coherence Gate → **resolved_flapping**
- resolved: Forward Signal Scanner → **resolved_flapping**
- resolved: Signal Tracking & Validation - Beat the Market → **resolved_flapping**
- resolved: Data Pipeline Reliability Test → **resolved_flapping**
- resolved: Mega Mutation Live Tracker → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 325.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 325.47h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 325.45h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 325.3h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 2.22h running (p90 3.36h)
  - Signal Integrator - Isolated Source Aggregator — 2.05h running (p90 2.32h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Master Automation Scheduler — run 50723294699 killed at 1796.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 287 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 29 · stack-kill: 8 · pr-close: 0 · external: 249
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 8 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (249) — the true R7 signal, investigate:
    - run 50717187216 Deploy Competition to Live Site — cancelled at 2026-12-21T02:55:08Z (branch main)
    - run 50717519686 Deploy Competition to Live Site — cancelled at 2026-12-21T02:55:39Z (branch main)
    - run 50717038359 Sports CLV Closing Capture — cancelled at 2026-12-21T02:59:52Z (branch main)
    - run 50718014556 Sports CLV Closing Capture — cancelled at 2026-12-21T03:17:18Z (branch main)
    - run 50716988635 Claude's Test - Portfolio Manager — cancelled at 2026-12-21T03:25:11Z (branch main)
    - run 50717100547 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-21T03:26:40Z (branch main)
    - run 50717281605 Winner Pattern Precursor Scanner — cancelled at 2026-12-21T03:27:57Z (branch main)
    - run 50720081990 Sports CLV Closing Capture — cancelled at 2026-12-21T03:31:02Z (branch main)
    - run 50717793426 Sustained Gainer Confluence Scanner — cancelled at 2026-12-21T03:32:00Z (branch main)
    - run 50719024786 [torontoevent.net] Spike Scanner — cancelled at 2026-12-21T03:35:06Z (branch main)
    - _(+229 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.85 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - H-323 Equity Forward Driver [weekly] — SKIPPED(budget): latest-run probe cap reached
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Hierarchical Bayesian Edge Update [daily] — SKIPPED(budget): latest-run probe cap reached
  - Honest Kill Switch [daily] — SKIPPED(budget): latest-run probe cap reached
  - hypothesis-registry-guard [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**11** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **200** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
