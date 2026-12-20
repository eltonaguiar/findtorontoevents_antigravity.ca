# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-20T00:46:44.077302+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-12T00:46:44.077302+00:00 → 2026-12-20T00:46:44.077302+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Protected Path Guard | hermes/coord0-adjudication-2026-12-19 | 2026-12-20T00:41:24Z | 0.09 | failure | NEVER (prune candidate if dormant) |
| Backfill Missing Audit Trail Sources | main | 2026-12-20T00:40:25Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-20T00:40:07Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| Regime Terminal  HMM Live Scanner | main | 2026-12-20T00:39:00Z | 0.13 | failure | yes |
| Portfolio Trackers (Real Money + Theory) | main | 2026-12-20T00:38:36Z | 0.14 | failure | yes |
| ML Battleground System F (Claws of Doom) | main | 2026-12-20T00:38:02Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Skyrocket Detector  Live Scanner | main | 2026-12-20T00:37:47Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-20T00:37:35Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Run Backtests & Deploy Dashboards | main | 2026-12-20T00:30:25Z | 0.27 | failure | NEVER (prune candidate if dormant) |
| Protected Path Guard | docs/money-maker-v3-adaptation | 2026-12-20T00:30:42Z | 0.27 | failure | NEVER (prune candidate if dormant) |

_(+28 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (53 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Protected Path Guard @ fix/intrabar-resolver-short-sign — cadence 24.0h, expect resolution by 2026-12-20T01:47:20.845646+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00
- FINDTORONTOEVENTS.CA Database Backups @ main — cadence 24.0h, expect resolution by 2026-12-20T09:40:24.740289+00:00

- resolved: audit3 Health Monitor → **escalated_scheduler_dead**
- resolved: DNA Genome Daily Pipeline → **escalated_still_broken**
- resolved: Claude Code Gainer ML Tracker → **resolved_flapping**
- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **resolved_flapping**
- resolved: Smart Picks Tracker → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 293.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 293.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 293.56h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 293.41h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 2.61h running (p90 3.1h)
  - Update Creator News — 2.18h running (p90 3.83h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Crypto Signal Engine — run 50537190862 killed at 1806.0s mid-step `?` — timeout problem, not churn
  - Crypto Signal Engine — run 50540182848 killed at 1772.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 293 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 0 · stack-kill: 9 · pr-close: 0 · external: 282
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 9 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (282) — the true R7 signal, investigate:
    - run 50526567634 Sports CLV Closing Capture — cancelled at 2026-12-19T19:10:28Z (branch main)
    - run 50528021287 Sports CLV Closing Capture — cancelled at 2026-12-19T19:20:32Z (branch main)
    - run 50526705563 Sustained Gainer Confluence Scanner — cancelled at 2026-12-19T19:27:48Z (branch main)
    - run 50529080730 Sports CLV Closing Capture — cancelled at 2026-12-19T19:29:32Z (branch main)
    - run 50527822679 Deploy Competition to Live Site — cancelled at 2026-12-19T19:31:10Z (branch main)
    - run 50527414883 [torontoevent.net] Spike Scanner — cancelled at 2026-12-19T19:33:31Z (branch main)
    - run 50527774085 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-19T19:35:14Z (branch main)
    - run 50527976865 Consensus Outcome Tracker — cancelled at 2026-12-19T19:35:36Z (branch main)
    - run 50528025956 Rapid Fire - NOW Scanner — cancelled at 2026-12-19T19:36:26Z (branch main)
    - run 50529974393 Sports CLV Closing Capture — cancelled at 2026-12-19T19:38:34Z (branch main)
    - _(+262 more in JSON)_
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
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **171** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
