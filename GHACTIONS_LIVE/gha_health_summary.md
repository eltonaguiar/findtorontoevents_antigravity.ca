# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T20:39:30.818402+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T20:39:30.818402+00:00 → 2026-12-18T20:39:30.818402+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CRYPTO SMART PICKS - Portfolio A/B/C/D Scanner | main | 2026-12-18T20:38:02Z | 0.02 | failure | yes |
| Audit Hourly Update | main | 2026-12-18T20:36:41Z | 0.05 | failure | yes |
| Market Beating System - Crypto & Forex Priority | main | 2026-12-18T20:36:10Z | 0.06 | failure | NEVER (prune candidate if dormant) |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T20:27:33Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-18T20:26:59Z | 0.21 | failure | yes |
| Mutation Lab  Strategy Evolution Pipeline | main | 2026-12-18T20:27:02Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Hourly Master Picks to Discord | main | 2026-12-18T20:25:48Z | 0.23 | failure | NEVER (prune candidate if dormant) |
| Data Pipeline Reliability Test | main | 2026-12-18T20:25:35Z | 0.23 | failure | NEVER (prune candidate if dormant) |
| Live Trading Bot | main | 2026-12-18T20:24:03Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| Meta-Strategy Permutation Engine | main | 2026-12-18T20:21:58Z | 0.29 | failure | NEVER (prune candidate if dormant) |

_(+33 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (57 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- CI Tests @ fix/2396-crypto-basis-fullwindow-qa — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- forward observations ingest @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- EQ forward tracker (EQ-04/EQ-05) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Audit Impact Tracker → **resolved_flapping**
- resolved: audit3 Health Monitor → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**
- resolved: Live Picks Tracker → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 265.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 265.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 265.43h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 265.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 3
  - KIMI Goldmine Data Collection — 3.45h running (p90 2.54h)
  - Branch Large File Duplicate Guard — 2.91h running (p90 0.0h)
  - Branch Large File Duplicate Guard — 2.9h running (p90 0.0h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 1
  - [torontoevent.net] Run Backtests & Deploy Dashboards — 15/15 cancelled (100%) — concurrency cancel-loop (own tick cancels own run)
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Incidents + Enhancements — Nightly Page Render — run 50352897562 killed at 621.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 327 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 29 · stack-kill: 5 · pr-close: 0 · external: 292
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 5 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (292) — the true R7 signal, investigate:
    - run 50320566290 Deploy Competition to Live Site — cancelled at 2026-12-18T15:10:13Z (branch main)
    - run 50320710241 Sports CLV Closing Capture — cancelled at 2026-12-18T15:11:15Z (branch main)
    - run 50323549629 Sports CLV Closing Capture — cancelled at 2026-12-18T15:21:29Z (branch main)
    - run 50323340254 Deploy Competition to Live Site — cancelled at 2026-12-18T15:22:43Z (branch main)
    - run 50325742510 Deploy Competition to Live Site — cancelled at 2026-12-18T15:26:59Z (branch main)
    - run 50320960391 Sustained Gainer Confluence Scanner — cancelled at 2026-12-18T15:28:01Z (branch main)
    - run 50326548634 Deploy Competition to Live Site — cancelled at 2026-12-18T15:28:55Z (branch main)
    - run 50325501508 Sports CLV Closing Capture — cancelled at 2026-12-18T15:31:33Z (branch main)
    - run 50322490364 [torontoevent.net] Spike Scanner — cancelled at 2026-12-18T15:33:01Z (branch main)
    - run 50323207863 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-18T15:35:00Z (branch main)
    - _(+272 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 1.0 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.1 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - Master Automation Scheduler @ main — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**17** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **136** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
