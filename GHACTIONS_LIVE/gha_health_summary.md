# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-11T12:48:28.999033+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-03T12:48:28.999033+00:00 → 2026-12-11T12:48:28.999033+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Penny Stock Daily Picks | main | 2026-12-11T12:37:23Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | main | 2026-12-11T11:56:14Z | 0.87 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (47 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2026-12-23T05:44:43.064028+00:00
- Kalshi snapshot (sports markets cache) @ fix/forward-trackers-20261209 — cadence 24.0h, expect resolution by 2026-12-11T13:47:26.583608+00:00
- ALPHA ENGINE - Incubator Strategies @ fix/forward-trackers-20261209 — cadence 24.0h, expect resolution by 2026-12-11T13:47:26.583608+00:00

- resolved: panel-filename-guard → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: DB Sync: findtorontoevents.ca  torontoevent.net → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 89.6h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 89.6h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 89.58h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 89.43h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Schedule Guard Gate — 0.03h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - ALPHA ENGINE Gainer Capture (15min) — run 48782221349 killed at 727.0s mid-step `Cache pip wheels` — timeout problem, not churn
  - Auto-Shutdown Source Monitor — run 48780684928 killed at 620.0s mid-step `Run auto-shutdown monitor` — timeout problem, not churn
  - Continuous Improvement Monitor — run 48782201972 killed at 606.0s mid-step `Set up Python` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 36 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 1 · stack-kill: 29 · pr-close: 0 · external: 3
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 29 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (3) — the true R7 signal, investigate:
    - run 48754570737 Conflict Marker Check — cancelled at 2026-12-11T09:29:38Z (branch fix/asterdex-klines-451)
    - run 48755815850 Conflict Marker Check — cancelled at 2026-12-11T09:37:24Z (branch fix/asterdex-klines-http451)
    - run 48763174367 Low-Score Winner Tracker — cancelled at 2026-12-11T10:28:48Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Signals — Non-LLM Emitters [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **343** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
