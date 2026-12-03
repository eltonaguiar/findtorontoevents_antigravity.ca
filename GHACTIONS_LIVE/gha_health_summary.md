# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-03T20:44:47.753162+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-25T20:44:47.753162+00:00 → 2026-12-03T20:44:47.753162+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 97/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-03T20:28:19Z | 0.27 | failure | NEVER (prune candidate if dormant) |
| Kalshi snapshot (sports markets cache) | main | 2026-12-03T19:38:04Z | 1.11 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/ml-lab-poc-mimo-lane | 2026-12-03T18:44:31Z | 2.0 | failure | NEVER (prune candidate if dormant) |
| CI Tests | chore/theory-lab-paper-desk | 2026-12-03T18:28:46Z | 2.27 | failure | NEVER (prune candidate if dormant) |
| CI Tests | chore/strategy-hub-v1 | 2026-12-03T18:28:36Z | 2.27 | failure | NEVER (prune candidate if dormant) |
| CI Tests | poc/live-picks-asset-scan | 2026-12-03T17:25:03Z | 3.33 | failure | NEVER (prune candidate if dormant) |
| Validation Gates (P0.0h) | investigate-litellm-port-conflict | 2026-12-03T17:13:42Z | 3.52 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| CI | main | 6/15 | Install dependencies | infra 4 / bug 0 |

**R2 monitor-next-run (18 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/bt-import-producer-auth-dedupe — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary-timeout — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-cred-resolution — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-trades-marker-schema-agnostic — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00

- resolved: Validation Gates (P0.0h) → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 3.68h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 4
  - Low-Score Winner Tracker — run 47174181734 killed at 317.0s mid-step `Commit tracking data` — timeout problem, not churn
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 47183676229 killed at 918.0s mid-step `Commit and push changes` — timeout problem, not churn
  - Non-Crypto A/B Portfolio Tracker — run 47183910030 killed at 617.0s mid-step `Commit results` — timeout problem, not churn
  - audit3 ledger — run 47176082149 killed at 917.0s mid-step `Commit ledger (data only, [skip ci])` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 4 · eviction-shaped: 1 · stack-kill: 1 · pr-close: 0 · external: 8
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 1 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (8) — the true R7 signal, investigate:
    - run 47150328842 Master Automation Scheduler — cancelled at 2026-12-03T16:25:31Z (branch main)
    - run 47157637229 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-03T17:02:00Z (branch main)
    - run 47157637160 No stale DB passwords — cancelled at 2026-12-03T17:02:01Z (branch main)
    - run 47172034802 CI Tests — cancelled at 2026-12-03T18:25:53Z (branch fix/ci-pin-385-peer-sweep-clock)
    - run 47172500619 QA Market Validation — cancelled at 2026-12-03T18:27:43Z (branch main)
    - run 47174266305 No stale DB passwords — cancelled at 2026-12-03T18:29:18Z (branch main)
    - run 47173567331 CI Tests — cancelled at 2026-12-03T18:31:06Z (branch fix/ci-pin-385-peer-sweep-clock)
    - run 47174319567 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-03T18:33:29Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **242** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
