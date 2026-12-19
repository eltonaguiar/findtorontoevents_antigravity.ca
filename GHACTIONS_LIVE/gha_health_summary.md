# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T16:39:45.679322+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T16:39:45.679322+00:00 → 2026-12-19T16:39:45.679322+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| GHA Skipped-Run Gate | main | 2026-12-19T16:26:28Z | 0.22 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-19T16:25:39Z | 0.24 | failure | NEVER (prune candidate if dormant) |
| Daily Feed Summary | main | 2026-12-19T16:06:11Z | 0.56 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/f821-runner-robustness | 2026-12-19T15:36:33Z | 1.05 | failure | NEVER (prune candidate if dormant) |
| Claude Code Gainer ML Tracker | main | 2026-12-19T15:18:20Z | 1.36 | failure | NEVER (prune candidate if dormant) |
| Copy Trader Forward Test | main | 2026-12-19T14:19:33Z | 2.34 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | main | 2026-12-19T13:46:23Z | 2.89 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (20 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Strategy Exploration (Scheduled) @ main — cadence 24.0h, expect resolution by 2026-12-19T17:40:05.277708+00:00
- audit3 Health Monitor @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00
- DNA Genome Daily Pipeline @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00

- resolved: Audit Impact Tracker → **resolved_flapping**
- resolved: Clean Ledger v2 Rebuild → **resolved_flapping**
- resolved: Buy Now Analysis & Tracking → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**
- resolved: Live Picks Tracker → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 285.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 285.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 285.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 285.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Regime Terminal  HMM Live Scanner — 3.49h running (p90 0.57h)
  - Test Portfolios  Hourly Strategy Validation — 3.32h running (p90 1.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 315 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 26 · stack-kill: 26 · pr-close: 0 · external: 263
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 26 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (263) — the true R7 signal, investigate:
    - run 50483642265 Sports CLV Closing Capture — cancelled at 2026-12-19T11:57:46Z (branch main)
    - run 50484462420 Sports CLV Closing Capture — cancelled at 2026-12-19T12:15:26Z (branch main)
    - run 50484430191 Meta-Strategy Permutation Engine — cancelled at 2026-12-19T12:16:49Z (branch main)
    - run 50483097052 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-19T12:17:41Z (branch main)
    - run 50483198744 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-19T12:17:57Z (branch main)
    - run 50486026495 Master Automation Scheduler — cancelled at 2026-12-19T12:18:18Z (branch main)
    - run 50483421517 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-19T12:18:27Z (branch main)
    - run 50483454439 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-19T12:18:53Z (branch main)
    - run 50484254713 Deploy Competition to Live Site — cancelled at 2026-12-19T12:22:15Z (branch main)
    - run 50483874439 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-19T12:24:20Z (branch main)
    - _(+243 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **262** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
