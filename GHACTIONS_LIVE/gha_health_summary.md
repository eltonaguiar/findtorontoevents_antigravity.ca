# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-06T16:39:43.471460+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-28T16:39:43.471460+00:00 → 2026-12-06T16:39:43.471460+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 92/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-06T16:34:24Z | 0.09 | failure | yes |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | main | 2026-12-06T16:25:02Z | 0.24 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | strategy-exploration-round2 | 2026-12-06T14:02:47Z | 2.62 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (28 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- Unified Audit Dashboard @ (none) — cadence 24.0h, expect resolution by 2026-12-06T21:39:43.785142+00:00
- .github/workflows/strategy-exploration.yml @ fix/panel-filename-guard-20261205 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- CI Tests @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- .github/workflows/strategy-exploration.yml @ ci-verify2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00

- resolved: Rapid Validation Engine → **resolved_flapping**
- resolved: Deploy Rise of the Claw Dashboard → **resolved_flapping**
- resolved: Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities → **escalated_still_broken**
- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 3.17h running (p90 1.2h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - [torontoevent.net] Deploy Competition to Live Site — run 47660684422 killed at 1817.0s mid-step `Deploy competition files to torontoevent.net via FTP` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 12 cancelled run(s) examined (12 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 2 · stack-kill: 1 · pr-close: 0 · external: 8
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 1 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (8) — the true R7 signal, investigate:
    - run 47648703464 Master Automation Scheduler — cancelled at 2026-12-06T12:21:15Z (branch main)
    - run 47649313175 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T12:30:17Z (branch main)
    - run 47648408745 Deploy Rise of the Claw Dashboard — cancelled at 2026-12-06T12:54:37Z (branch main)
    - run 47651919719 CI Tests — cancelled at 2026-12-06T12:59:07Z (branch gate-sweep-20261206)
    - run 47654170630 QA Market Validation — cancelled at 2026-12-06T13:30:05Z (branch main)
    - run 47668725299 Protected Path Guard — cancelled at 2026-12-06T15:44:28Z (branch main)
    - run 47672012839 Master Automation Scheduler — cancelled at 2026-12-06T16:16:43Z (branch main)
    - run 47672440362 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T16:23:00Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - AsterDEX Paper Trading — skip ratio 1.0 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **228** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
