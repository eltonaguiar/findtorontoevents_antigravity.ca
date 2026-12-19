# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T00:46:33.256838+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T00:46:33.256838+00:00 → 2026-12-19T00:46:33.256838+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-19T00:42:40Z | 0.06 | failure | NEVER (prune candidate if dormant) |
| GHCOPILOT prospective paper monitor | main | 2026-12-19T00:40:13Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| Low-Score Winner Tracker | main | 2026-12-19T00:34:22Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| Live Picks Tracker | main | 2026-12-19T00:33:43Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| ML Strategy Reviver Bridge & Standalone | main | 2026-12-19T00:33:56Z | 0.21 | failure | yes |
| Hourly Master Picks to Discord | main | 2026-12-19T00:34:10Z | 0.21 | failure | yes |
| GHA log archive (quota-friendly) | main | 2026-12-19T00:33:29Z | 0.22 | failure | yes |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | main | 2026-12-19T00:33:16Z | 0.22 | failure | yes |
| Missed Opportunity Analyzer Hourly Self-Improvement | main | 2026-12-19T00:26:24Z | 0.34 | failure | NEVER (prune candidate if dormant) |
| Claude Code Gainer ML Tracker | main | 2026-12-19T00:09:22Z | 0.62 | failure | NEVER (prune candidate if dormant) |

_(+11 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (37 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- forward observations ingest @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- EQ forward tracker (EQ-04/EQ-05) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- ETF forward tracker (ET-02/03/04/05/07) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- Schema Drift Audit @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: LIVE SPIKE TRADING - Autonomous Crypto Monitor → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Specialized Scanners - Rocket, Short Engine, TSMOM — 3.19h running (p90 n/a)
  - [torontoevent.net] Deploy Rise of the Claw — 2.92h running (p90 1.91h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 323 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 30 · stack-kill: 0 · pr-close: 0 · external: 293
  - external residual (293) — the true R7 signal, investigate:
    - run 50362588642 Sports CLV Closing Capture — cancelled at 2026-12-18T18:47:27Z (branch main)
    - run 50362650060 [torontoevent.net] Run Backtests & Deploy Dashboards — cancelled at 2026-12-18T18:53:32Z (branch main)
    - run 50364264087 Sports CLV Closing Capture — cancelled at 2026-12-18T18:56:35Z (branch main)
    - run 50365680429 Deploy Competition to Live Site — cancelled at 2026-12-18T19:00:51Z (branch main)
    - run 50366657534 Deploy Competition to Live Site — cancelled at 2026-12-18T19:08:51Z (branch main)
    - run 50365896871 Sports CLV Closing Capture — cancelled at 2026-12-18T19:10:32Z (branch main)
    - run 50365359531 [torontoevent.net] Run Backtests & Deploy Dashboards — cancelled at 2026-12-18T19:11:08Z (branch main)
    - run 50363997099 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-18T19:16:17Z (branch main)
    - run 50368380375 Sports CLV Closing Capture — cancelled at 2026-12-18T19:20:49Z (branch main)
    - run 50364938371 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-18T19:21:49Z (branch main)
    - _(+273 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - F821 undefined names [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**23** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **151** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
