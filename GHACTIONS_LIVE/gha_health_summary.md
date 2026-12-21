# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-21T12:41:32.454907+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-13T12:41:32.454907+00:00 → 2026-12-21T12:41:32.454907+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 135/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-21T12:39:50Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| Sidecar Status Markdown Update | main | 2026-12-21T12:34:13Z | 0.12 | failure | yes |
| Audit Impact Tracker | main | 2026-12-21T12:34:01Z | 0.13 | failure | NEVER (prune candidate if dormant) |
| Regime Terminal  HMM Live Scanner | main | 2026-12-21T12:32:21Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Refresh Movies Databases (50webs + GoDaddy) | main | 2026-12-21T12:30:36Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| Live Picks Tracker | main | 2026-12-21T12:30:23Z | 0.19 | failure | yes |
| GHA log archive (quota-friendly) | main | 2026-12-21T12:30:25Z | 0.19 | failure | yes |
| DB Freshness Guardian | main | 2026-12-21T12:29:40Z | 0.2 | failure | yes |
| Quick Guess ML Agent | main | 2026-12-21T12:24:00Z | 0.29 | failure | NEVER (prune candidate if dormant) |
| Mercury 2  Signal Scanner | main | 2026-12-21T12:18:54Z | 0.38 | failure | NEVER (prune candidate if dormant) |

_(+24 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (64 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-21T13:39:24.598986+00:00
- Protected Path Guard @ fix/outcome-upsert-forward-test-only — cadence 24.0h, expect resolution by 2026-12-21T21:39:45.723417+00:00

- resolved: Forex Smart Picks Scanner → **resolved_flapping**
- resolved: Proven Strategies Scanner → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: Daily Feed Summary → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 329.49h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 329.49h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 329.47h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 329.32h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Copy Trader Forward Test — 2.06h running (p90 1.87h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - DNA Genome Daily Pipeline — run 50798723325 killed at 1180.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 257 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 29 · stack-kill: 0 · pr-close: 0 · external: 227
  - external residual (227) — the true R7 signal, investigate:
    - run 50749728717 Sports CLV Closing Capture — cancelled at 2026-12-21T07:29:17Z (branch main)
    - run 50748527076 [torontoevent.net] Spike Scanner — cancelled at 2026-12-21T07:33:40Z (branch main)
    - run 50749167450 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-21T07:35:25Z (branch main)
    - run 50751625924 Sports CLV Closing Capture — cancelled at 2026-12-21T07:38:31Z (branch main)
    - run 50749956899 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-21T07:42:38Z (branch main)
    - run 50750009450 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-21T07:43:41Z (branch main)
    - run 50750221916 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — cancelled at 2026-12-21T07:46:00Z (branch main)
    - run 50752956494 Sports CLV Closing Capture — cancelled at 2026-12-21T07:48:15Z (branch main)
    - run 50750895731 Claude's Test - Portfolio Manager — cancelled at 2026-12-21T07:50:12Z (branch main)
    - run 50750911473 GHA log archive (quota-friendly) — cancelled at 2026-12-21T07:50:15Z (branch main)
    - _(+207 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 1.2 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 4
  - Deploy FindCryptoPairs to FTP — skip ratio 0.91 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - Deploy Competition to Live Site — skip ratio 0.82 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - forward observations ingest [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **185** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
