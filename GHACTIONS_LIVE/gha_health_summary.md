# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T04:39:42.150155+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T04:39:42.150155+00:00 → 2026-12-18T04:39:42.150155+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| FINDTORONTOEVENTS.CA Database Backups | main | 2026-12-18T04:38:21Z | 0.02 | failure | NEVER (prune candidate if dormant) |
| GHA Skipped-Run Gate | main | 2026-12-18T04:28:48Z | 0.18 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T04:26:53Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-18T04:25:31Z | 0.24 | failure | yes |
| Schema Drift Audit | main | 2026-12-18T04:25:08Z | 0.24 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-18T04:22:10Z | 0.29 | failure | NEVER (prune candidate if dormant) |
| Signal Tracking & Validation - Beat the Market | main | 2026-12-18T03:34:22Z | 1.09 | failure | NEVER (prune candidate if dormant) |
| Signal Recorder | main | 2026-12-18T03:34:34Z | 1.09 | failure | NEVER (prune candidate if dormant) |
| Copy Trader Portfolio Tracker | main | 2026-12-18T03:34:08Z | 1.09 | failure | yes |
| Mercury 2  Signal Scanner | main | 2026-12-18T03:32:50Z | 1.11 | failure | yes |

_(+16 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (37 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- Quant Auditor (deep nightly) @ main — cadence 24.0h, expect resolution by 2026-12-18T09:39:24.218204+00:00
- CI Tests @ fix/canonical-labels-penny-meme — cadence 24.0h, expect resolution by 2026-12-18T17:39:43.470583+00:00
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- CI Tests @ fix/2396-crypto-basis-fullwindow-qa — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00

- resolved: Statistical Rigor Validation - Thousands of Signals → **escalated_still_broken**
- resolved: Audit Impact Tracker → **resolved_flapping**
- resolved: Analyst Tracker  Top 20 Crypto Analysts → **resolved_flapping**
- resolved: Deploy Competition to Live Site → **resolved_flapping**
- resolved: Mercury 2  Signal Scanner → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 249.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 249.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 249.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 249.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Enhanced ML Crypto Train & Predict — 3.88h running (p90 1.99h)
  - Rapid Fire - NOW Scanner — 3.45h running (p90 1.63h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Polymarket Prediction Market Signals (Multi-Asset) — run 50192040348 killed at 1186.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 296 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 23 · stack-kill: 9 · pr-close: 0 · external: 263
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 9 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (263) — the true R7 signal, investigate:
    - run 50175328327 Sports CLV Closing Capture — cancelled at 2026-12-17T22:50:34Z (branch main)
    - run 50176984459 Sports CLV Closing Capture — cancelled at 2026-12-17T22:59:43Z (branch main)
    - run 50178541102 Sports CLV Closing Capture — cancelled at 2026-12-17T23:11:47Z (branch main)
    - run 50175267743 Crypto Signal Engine — cancelled at 2026-12-17T23:11:58Z (branch main)
    - run 50175656351 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-17T23:13:33Z (branch main)
    - run 50176968081 Claude's Test - Portfolio Manager — cancelled at 2026-12-17T23:22:12Z (branch main)
    - run 50180608514 Sports CLV Closing Capture — cancelled at 2026-12-17T23:22:49Z (branch main)
    - run 50177408152 Winner Pattern Precursor Scanner — cancelled at 2026-12-17T23:23:57Z (branch main)
    - run 50182574381 Deploy Competition to Live Site — cancelled at 2026-12-17T23:24:26Z (branch main)
    - run 50180043456 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-17T23:34:45Z (branch main)
    - _(+243 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **193** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
