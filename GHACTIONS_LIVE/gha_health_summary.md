# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-10T20:41:15.470389+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-02T20:41:15.470389+00:00 → 2026-12-10T20:41:15.470389+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 107/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-10T20:27:22Z | 0.23 | failure | yes |
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | main | 2026-12-10T20:23:34Z | 0.29 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/deploy-health-watchdog | 2026-12-10T18:18:52Z | 2.37 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | feat/deploy-health-watchdog | 2026-12-10T18:11:55Z | 2.49 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (90 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- CI Tests @ dependabot/pip/scikit-learn-1.9.1 — cadence 24.0h, expect resolution by 2026-12-10T21:39:57.234395+00:00
- CI Tests @ feat/gha-tracker-status-page — cadence 24.0h, expect resolution by 2026-12-10T21:39:57.234395+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Automated Reporting → **escalated_scheduler_dead**
- resolved: KIMI_FEB172026 - Live Trading System → **escalated_scheduler_dead**
- resolved: [torontoevent.net] Run Backtests & Deploy Dashboards → **escalated_scheduler_dead**
- resolved: Claude Code Gainer ML Tracker → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 73.48h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 73.48h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 73.46h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 73.31h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 18 cancelled run(s) examined (18 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 1 · stack-kill: 8 · pr-close: 0 · external: 9
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 8 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (9) — the true R7 signal, investigate:
    - run 48593982278 Conflict Marker Check — cancelled at 2026-12-10T16:32:28Z (branch fix/ci-zero-job-and-actionlint-install)
    - run 48607641560 Conflict Marker Check — cancelled at 2026-12-10T17:43:35Z (branch fix/ml-health-report-staleness-and-alive-features)
    - run 48608220171 Conflict Marker Check — cancelled at 2026-12-10T17:46:28Z (branch fix/feature-health-btc-trend-unbound)
    - run 48610052512 Conflict Marker Check — cancelled at 2026-12-10T17:55:45Z (branch fix/model-freshness-git-age-not-checkout-mtime)
    - run 48621668619 No stale DB passwords — cancelled at 2026-12-10T18:54:03Z (branch main)
    - run 48621668636 Workflow PYTHONPATH Guard — cancelled at 2026-12-10T18:54:08Z (branch main)
    - run 48621668684 Workflow lint (actionlint) — cancelled at 2026-12-10T18:54:08Z (branch main)
    - run 48621668726 Literal Secret Ratchet — cancelled at 2026-12-10T18:54:08Z (branch main)
    - run 48621668686 Fix Survival — cancelled at 2026-12-10T18:54:08Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **313** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
