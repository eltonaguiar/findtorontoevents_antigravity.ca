# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-10T08:46:18.578032+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-02T08:46:18.578032+00:00 → 2026-12-10T08:46:18.578032+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 105/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| DNA Genome Daily Pipeline | main | 2026-12-10T08:20:58Z | 0.42 | failure | NEVER (prune candidate if dormant) |
| Tribunal Runtime Gate | fix/ttn-verify-cannot-fail | 2026-12-10T06:55:56Z | 1.84 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (102 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ fix/f821-np-htf-logger-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ fix/f821-pd-import-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ kanban/t_0e9d498d-prereg-bar-registry — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: [torontoevent.net] Deploy Competition to Live Site → **resolved_flapping**
- resolved: Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 61.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 61.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 61.55h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 61.4h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - [torontoevent.net] Spike Scanner — 0.09h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 17 cancelled run(s) examined (17 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 2 · stack-kill: 0 · pr-close: 0 · external: 15
  - external residual (15) — the true R7 signal, investigate:
    - run 48489857693 CI Tests — cancelled at 2026-12-10T06:53:33Z (branch main)
    - run 48490992471 CI Tests — cancelled at 2026-12-10T06:59:21Z (branch main)
    - run 48494699005 Workflow lint (actionlint) — cancelled at 2026-12-10T07:19:52Z (branch main)
    - run 48494698388 Conflict Marker Check — cancelled at 2026-12-10T07:19:53Z (branch main)
    - run 48494698455 CI Tests — cancelled at 2026-12-10T07:31:29Z (branch main)
    - run 48497140493 Conflict Marker Check — cancelled at 2026-12-10T07:37:01Z (branch main)
    - run 48496228942 CI Tests — cancelled at 2026-12-10T07:37:09Z (branch main)
    - run 48500529376 CI Tests — cancelled at 2026-12-10T08:09:18Z (branch main)
    - run 48501901430 CI Tests — cancelled at 2026-12-10T08:14:59Z (branch main)
    - run 48502770796 CI Tests — cancelled at 2026-12-10T08:24:43Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.2 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.8 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **485** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
