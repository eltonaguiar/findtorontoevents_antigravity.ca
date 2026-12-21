# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T00:57:10.882086+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T00:57:10.882086+00:00 → 2026-12-21T00:57:10.882086+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/q7-f821-gate-swallow | 2026-12-21T00:54:28Z | 0.05 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-21T00:50:07Z | 0.12 | failure | yes |
| gha-quality-framework | main | 2026-12-21T00:47:25Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Crypto Signal Engine | main | 2026-12-21T00:16:23Z | 0.68 | failure | NEVER (prune candidate if dormant) |
| Deploy Competition to Live Site | main | 2026-12-21T00:15:42Z | 0.69 | failure | yes |
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-21T00:15:31Z | 0.69 | failure | yes |
| KIMI_FEB172026 - Live Trading System | main | 2026-12-21T00:14:51Z | 0.71 | failure | NEVER (prune candidate if dormant) |
| Forward Trade Tracking v2 | main | 2026-12-21T00:13:33Z | 0.73 | failure | yes |
| Master Automation Scheduler | main | 2026-12-21T00:12:09Z | 0.75 | failure | NEVER (prune candidate if dormant) |
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-21T00:03:19Z | 0.9 | failure | yes |

_(+13 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (47 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Forex Smart Picks Scanner @ main — cadence 168.0h, expect resolution by 2027-01-01T13:40:07.617898+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00

- resolved: Claude Code Gainer ML Tracker → **resolved_flapping**
- resolved: DB Freshness Guardian → **resolved_flapping**
- resolved: Hourly Master Picks to Discord → **resolved_flapping**
- resolved: Contested Pick Checker (Claude vs Antigravity) → **resolved_flapping**
- resolved: ML Battleground System F (Claws of Doom) → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 317.75h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 317.75h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 317.73h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 317.58h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - ML Strategy Reviver Bridge & Standalone — 2.74h running (p90 3.88h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Crypto Signal Engine — run 50677528056 killed at 1830.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 336 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 29 · stack-kill: 14 · pr-close: 0 · external: 292
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 14 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (292) — the true R7 signal, investigate:
    - run 50664467712 Sports CLV Closing Capture — cancelled at 2026-12-20T18:51:46Z (branch main)
    - run 50663633533 Deploy Competition to Live Site — cancelled at 2026-12-20T18:55:42Z (branch main)
    - run 50666161824 Deploy Competition to Live Site — cancelled at 2026-12-20T18:57:00Z (branch main)
    - run 50665742495 Sports CLV Closing Capture — cancelled at 2026-12-20T19:01:40Z (branch main)
    - run 50664201858 Consensus Outcome Tracker — cancelled at 2026-12-20T19:08:58Z (branch main)
    - run 50664326148 Rapid Fire - NOW Scanner — cancelled at 2026-12-20T19:09:55Z (branch main)
    - run 50666795994 Sports CLV Closing Capture — cancelled at 2026-12-20T19:11:36Z (branch main)
    - run 50664566319 Crypto Signal Engine — cancelled at 2026-12-20T19:11:36Z (branch main)
    - run 50664901905 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-20T19:13:34Z (branch main)
    - run 50665346225 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-20T19:16:52Z (branch main)
    - _(+272 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.9 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.82 — perpetual skip: dead code / broken filter (if: always false or paths never match)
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

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **164** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
