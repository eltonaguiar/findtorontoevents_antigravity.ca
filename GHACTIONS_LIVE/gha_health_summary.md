# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-20T12:40:13.593489+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-12T12:40:13.593489+00:00 → 2026-12-20T12:40:13.593489+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 134/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Signal Recorder | main | 2026-12-20T12:38:17Z | 0.03 | failure | yes |
| Quick Guess ML Agent | main | 2026-12-20T12:38:40Z | 0.03 | failure | yes |
| Hub Data Sync | main | 2026-12-20T12:38:29Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| Forward Signal Scanner | main | 2026-12-20T12:35:35Z | 0.08 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-20T12:34:10Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| Master Automation Scheduler | main | 2026-12-20T12:33:11Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-20T12:31:40Z | 0.14 | failure | NEVER (prune candidate if dormant) |
| Crypto Signal Engine | main | 2026-12-20T12:28:38Z | 0.19 | failure | yes |
| Live Picks Tracker | main | 2026-12-20T12:28:05Z | 0.2 | failure | yes |
| What Worked Active Picks Insights | main | 2026-12-20T12:27:53Z | 0.21 | failure | NEVER (prune candidate if dormant) |

_(+11 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (40 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Forex Smart Picks Scanner @ main — cadence 168.0h, expect resolution by 2027-01-01T13:40:07.617898+00:00
- Quant Auditor (deep nightly) @ main — cadence 24.0h, expect resolution by 2026-12-20T13:40:07.617898+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00

- resolved: Auto-Shutdown Source Monitor → **escalated_still_broken**
- resolved: FINDTORONTOEVENTS.CA Database Backups → **escalated_scheduler_dead**
- resolved: KIMI_FEB172026 - Live Trading System → **resolved_flapping**
- resolved: Outcome Resolver  Validate Unresolved Picks → **resolved_flapping**
- resolved: Claude Gainer Short-Term Predictor → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 305.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 305.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 305.45h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 305.3h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Market Beating System - Crypto & Forex Priority — 3.85h running (p90 2.86h)
  - FC-CRYPTO PRO Top Actionable Picks — 3.72h running (p90 1.63h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 326 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 0 · stack-kill: 16 · pr-close: 0 · external: 310
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 16 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (310) — the true R7 signal, investigate:
    - run 50591789495 Sports CLV Closing Capture — cancelled at 2026-12-20T06:46:32Z (branch main)
    - run 50592872073 Sports CLV Closing Capture — cancelled at 2026-12-20T06:56:11Z (branch main)
    - run 50591771931 Sustained Gainer Confluence Scanner — cancelled at 2026-12-20T06:57:43Z (branch main)
    - run 50592045097 [torontoevent.net] Spike Scanner — cancelled at 2026-12-20T07:06:20Z (branch main)
    - run 50592156081 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-20T07:10:37Z (branch main)
    - run 50592242915 Consensus Outcome Tracker — cancelled at 2026-12-20T07:12:07Z (branch main)
    - run 50592291171 Rapid Fire - NOW Scanner — cancelled at 2026-12-20T07:13:01Z (branch main)
    - run 50593691424 Sports CLV Closing Capture — cancelled at 2026-12-20T07:13:02Z (branch main)
    - run 50592289578 Regime Terminal  HMM Live Scanner — cancelled at 2026-12-20T07:13:22Z (branch main)
    - run 50592606709 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-20T07:15:38Z (branch main)
    - _(+290 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 3
  - Deploy FindCryptoPairs to FTP — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - F821 undefined names [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**11** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **167** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
