# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T16:39:53.987337+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T16:39:53.987337+00:00 → 2026-12-21T16:39:53.987337+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 132/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Live Trading Bot - Canada Edition | main | 2026-12-21T16:35:15Z | 0.08 | failure | yes |
| Daily Feed Summary | main | 2026-12-21T16:33:56Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-21T16:27:24Z | 0.21 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-21T16:26:27Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-21T16:24:23Z | 0.26 | failure | yes |
| Workflow lint (actionlint) | dependabot/pip/genome/scipy-gte-1.18.1 | 2026-12-21T16:06:59Z | 0.55 | failure | NEVER (prune candidate if dormant) |
| Weekly score quartile spread | main | 2026-12-21T15:53:31Z | 0.77 | failure | NEVER (prune candidate if dormant) |
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-21T15:17:52Z | 1.37 | failure | yes |
| ML Battleground System F (Claws of Doom) | main | 2026-12-21T15:10:25Z | 1.49 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (41 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Protected Path Guard @ fix/outcome-upsert-forward-test-only — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00
- Protected Path Guard @ fix/quarantine-unmeasurable-mega-mutation — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00
- Protected Path Guard @ fix/picks-payload-timestamps — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00

- resolved: Forex Smart Picks Scanner → **resolved_flapping**
- resolved: Backfill Missing Audit Trail Sources → **escalated_still_broken**
- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **escalated_scheduler_dead**
- resolved: Proven Strategies Scanner → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 333.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 333.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 333.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 333.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Coinglass DNA Scanner — 4.03h running (p90 1.73h)
  - Update Creator News — 2.03h running (p90 3.08h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - DNA Genome Daily Pipeline — run 50798723325 killed at 1180.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 297 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 22 · stack-kill: 5 · pr-close: 0 · external: 269
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 5 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (269) — the true R7 signal, investigate:
    - run 50792070317 Sports CLV Closing Capture — cancelled at 2026-12-21T11:46:23Z (branch main)
    - run 50793595652 Sports CLV Closing Capture — cancelled at 2026-12-21T11:56:42Z (branch main)
    - run 50791519352 [torontoevent.net] Spike Scanner — cancelled at 2026-12-21T12:09:00Z (branch main)
    - run 50791845165 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-21T12:14:11Z (branch main)
    - run 50795260606 Sports CLV Closing Capture — cancelled at 2026-12-21T12:17:15Z (branch main)
    - run 50792701377 Crypto Signal Engine — cancelled at 2026-12-21T12:18:49Z (branch main)
    - run 50795388010 Meta-Strategy Permutation Engine — cancelled at 2026-12-21T12:18:55Z (branch main)
    - run 50792951999 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-21T12:20:25Z (branch main)
    - run 50793122710 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-21T12:20:32Z (branch main)
    - run 50798725191 Master Automation Scheduler — cancelled at 2026-12-21T12:20:53Z (branch main)
    - _(+249 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.0 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - F821 undefined names [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **232** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
