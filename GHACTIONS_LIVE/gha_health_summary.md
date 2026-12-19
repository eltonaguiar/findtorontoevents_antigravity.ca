# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T08:39:24.687556+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T08:39:24.687556+00:00 → 2026-12-19T08:39:24.687556+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 133/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-19T08:28:26Z | 0.18 | failure | yes |
| GHA Skipped-Run Gate | main | 2026-12-19T08:27:58Z | 0.19 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-19T08:26:24Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| Low-Score Winner Tracker | main | 2026-12-19T08:23:34Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-19T08:23:59Z | 0.26 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-19T08:16:16Z | 0.39 | failure | NEVER (prune candidate if dormant) |
| Mutation Lab  Strategy Evolution Pipeline | main | 2026-12-19T08:12:36Z | 0.45 | failure | NEVER (prune candidate if dormant) |
| TradingView Strategy Scanner | main | 2026-12-19T08:08:26Z | 0.52 | failure | NEVER (prune candidate if dormant) |
| guard-bare-git-add | main | 2026-12-19T08:08:16Z | 0.52 | failure | NEVER (prune candidate if dormant) |
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-19T08:03:30Z | 0.6 | failure | yes |

_(+23 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (44 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- EQ forward tracker (EQ-04/EQ-05) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- ETF forward tracker (ET-02/03/04/05/07) @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- Schema Drift Audit @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00

- resolved: forward observations ingest → **resolved_flapping**
- resolved: Audit Impact Tracker → **resolved_flapping**
- resolved: Buy Now Analysis & Tracking → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 277.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 277.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 277.43h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 277.28h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Coinglass DNA Scanner — 3.08h running (p90 1.0h)
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 2.36h running (p90 2.98h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - QUAN ENGINE - Live Autonomous Scanner — run 50453829406 killed at 1501.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 336 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 18 · stack-kill: 20 · pr-close: 0 · external: 297
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 20 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (297) — the true R7 signal, investigate:
    - run 50436290742 Sports CLV Closing Capture — cancelled at 2026-12-19T03:27:36Z (branch main)
    - run 50435646640 [torontoevent.net] Spike Scanner — cancelled at 2026-12-19T03:33:55Z (branch main)
    - run 50436006821 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-19T03:35:44Z (branch main)
    - run 50436160816 Consensus Outcome Tracker — cancelled at 2026-12-19T03:36:21Z (branch main)
    - run 50436293562 Rapid Fire - NOW Scanner — cancelled at 2026-12-19T03:37:17Z (branch main)
    - run 50437700162 Sports CLV Closing Capture — cancelled at 2026-12-19T03:37:25Z (branch main)
    - run 50436420312 Crypto Signal Engine — cancelled at 2026-12-19T03:40:32Z (branch main)
    - run 50436547303 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-19T03:42:39Z (branch main)
    - run 50436550554 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-19T03:43:49Z (branch main)
    - run 50436604803 Master Automation Scheduler — cancelled at 2026-12-19T03:45:02Z (branch main)
    - _(+277 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 1.0 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Full-site JS errors (live) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Full Suite Timing (non-blocking) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
  - Futures Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Strategy Genome Evolution [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Genome Price Integrity Guard [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **200** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
