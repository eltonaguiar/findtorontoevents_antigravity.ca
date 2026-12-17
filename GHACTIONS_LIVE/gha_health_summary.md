# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-17T20:39:18.733785+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-09T20:39:18.733785+00:00 → 2026-12-17T20:39:18.733785+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| LIVE SPIKE TRADING - Autonomous Crypto Monitor | main | 2026-12-17T20:35:33Z | 0.06 | failure | yes |
| LuxAlgo Signal Generator | main | 2026-12-17T20:35:45Z | 0.06 | failure | yes |
| Meta-Strategy Permutation Engine | main | 2026-12-17T20:35:21Z | 0.07 | failure | yes |
| Audit Impact Tracker | main | 2026-12-17T20:32:38Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| Analyst Tracker  Top 20 Crypto Analysts | main | 2026-12-17T20:31:16Z | 0.13 | failure | yes |
| GHA Skipped-Run Gate | main | 2026-12-17T20:27:27Z | 0.2 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-17T20:25:50Z | 0.22 | failure | yes |
| [torontoevent.net] Deploy Rise of the Claw | main | 2026-12-17T20:26:06Z | 0.22 | failure | yes |
| Deploy Competition to Live Site | main | 2026-12-17T20:26:19Z | 0.22 | failure | yes |
| Portfolio Trackers (Real Money + Theory) | main | 2026-12-17T20:24:38Z | 0.24 | failure | yes |

_(+15 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (39 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/2330-deploy-unknown-flag-guard — cadence 24.0h, expect resolution by 2026-12-17T21:42:19.188000+00:00
- CI Tests @ fix/cred-sweep-fail-loud-auth — cadence 24.0h, expect resolution by 2026-12-17T21:42:19.188000+00:00
- CI Tests @ fix/2329-disable-stale-review — cadence 24.0h, expect resolution by 2026-12-17T21:42:19.188000+00:00
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-18T01:49:26.211378+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 241.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 241.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 241.43h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 241.28h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 2.45h running (p90 1.84h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 1
  - [torontoevent.net] Run Backtests & Deploy Dashboards — 14/15 cancelled (93%) — concurrency cancel-loop (own tick cancels own run)
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 289 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 29 · stack-kill: 2 · pr-close: 0 · external: 258
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (258) — the true R7 signal, investigate:
    - run 50077832174 Sports CLV Closing Capture — cancelled at 2026-12-17T14:47:17Z (branch main)
    - run 50079897609 Sports CLV Closing Capture — cancelled at 2026-12-17T14:57:14Z (branch main)
    - run 50077074143 [torontoevent.net] Spike Scanner — cancelled at 2026-12-17T15:05:51Z (branch main)
    - run 50077655561 Consensus Outcome Tracker — cancelled at 2026-12-17T15:10:32Z (branch main)
    - run 50077668075 Top Gainers Spike Scanner — cancelled at 2026-12-17T15:10:33Z (branch main)
    - run 50081954070 Sports CLV Closing Capture — cancelled at 2026-12-17T15:11:58Z (branch main)
    - run 50078020432 Regime Terminal  HMM Live Scanner — cancelled at 2026-12-17T15:11:59Z (branch main)
    - run 50078533487 Crypto Signal Engine — cancelled at 2026-12-17T15:13:25Z (branch main)
    - run 50079087689 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-17T15:14:46Z (branch main)
    - run 50079637415 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-17T15:16:00Z (branch main)
    - _(+238 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.92 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**11** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **159** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
