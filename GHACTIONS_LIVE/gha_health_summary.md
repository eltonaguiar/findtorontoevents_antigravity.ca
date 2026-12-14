# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-14T08:46:14.038774+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-06T08:46:14.038774+00:00 → 2026-12-14T08:46:14.038774+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 99/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Check Streamer Live Status | main | 2026-12-14T08:37:08Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-14T08:36:57Z | 0.15 | failure | NEVER (prune candidate if dormant) |
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-14T07:58:11Z | 0.8 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (21 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 157.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 157.57h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 157.55h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 157.4h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 2 · stack-kill: 11 · pr-close: 0 · external: 1
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 11 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (1) — the true R7 signal, investigate:
    - run 49231165588 F821 undefined names — cancelled at 2026-12-14T06:58:07Z (branch fix/sports-clv-month-credit-guard)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Hierarchical Bayesian Edge Update [daily] — SKIPPED(budget): latest-run probe cap reached
  - Honest Kill Switch [daily] — SKIPPED(budget): latest-run probe cap reached
  - hypothesis-registry-guard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Hyro daily (filter + backtest) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Insider Trades Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - macd_rsi_m048 Shadow Generator [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **326** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
