# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T12:40:07.617898+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T12:40:07.617898+00:00 → 2026-12-18T12:40:07.617898+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 128/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Strategy Exploration (Scheduled) | main | 2026-12-18T12:38:33Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| LIVE SPIKE TRADING - Autonomous Crypto Monitor | main | 2026-12-18T12:33:41Z | 0.11 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T12:30:02Z | 0.17 | failure | NEVER (prune candidate if dormant) |
| Clean Ledger v2 Rebuild | main | 2026-12-18T12:29:26Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| Live Picks Tracker | main | 2026-12-18T12:15:18Z | 0.41 | failure | yes |
| Meta-Strategy Permutation Engine | main | 2026-12-18T12:15:29Z | 0.41 | failure | yes |
| Forward Trade Tracking v2 | main | 2026-12-18T12:06:51Z | 0.55 | failure | yes |
| Regime Terminal  HMM Live Scanner | main | 2026-12-18T12:00:09Z | 0.67 | failure | yes |
| [torontoevent.net] Deploy Rise of the Claw | main | 2026-12-18T11:58:48Z | 0.69 | failure | NEVER (prune candidate if dormant) |
| Coinglass DNA Scanner | main | 2026-12-18T11:57:05Z | 0.72 | failure | NEVER (prune candidate if dormant) |

_(+18 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (39 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/canonical-labels-penny-meme — cadence 24.0h, expect resolution by 2026-12-18T17:39:43.470583+00:00
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- CI Tests @ fix/2396-crypto-basis-fullwindow-qa — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- forward observations ingest @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00

- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **escalated_still_broken**
- resolved: Quant Auditor (deep nightly) → **escalated_still_broken**
- resolved: Analyst Tracker  Top 20 Crypto Analysts → **resolved_flapping**
- resolved: Pick Monitor & Price Validator (30min) → **resolved_flapping**
- resolved: Contested Pick Checker (Claude vs Antigravity) → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 2.47h running (p90 2.21h)
  - Signal Integrator - Isolated Source Aggregator — 2.31h running (p90 3.35h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 319 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 30 · stack-kill: 14 · pr-close: 0 · external: 275
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 14 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (275) — the true R7 signal, investigate:
    - run 50241195910 Sports CLV Closing Capture — cancelled at 2026-12-18T06:48:14Z (branch main)
    - run 50242914227 Sports CLV Closing Capture — cancelled at 2026-12-18T06:57:34Z (branch main)
    - run 50243852831 Deploy Competition to Live Site — cancelled at 2026-12-18T06:59:04Z (branch main)
    - run 50241938568 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-18T07:10:52Z (branch main)
    - run 50242117982 Consensus Outcome Tracker — cancelled at 2026-12-18T07:13:03Z (branch main)
    - run 50244140687 Sports CLV Closing Capture — cancelled at 2026-12-18T07:13:42Z (branch main)
    - run 50242337023 Crypto Signal Engine — cancelled at 2026-12-18T07:15:35Z (branch main)
    - run 50242492185 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-18T07:16:43Z (branch main)
    - run 50242652757 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-18T07:17:08Z (branch main)
    - run 50242862623 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-18T07:18:04Z (branch main)
    - _(+255 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.92 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - F821 undefined names [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Survival [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - Full-site JS errors (live) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **165** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
