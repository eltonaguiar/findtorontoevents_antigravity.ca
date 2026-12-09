# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-09T12:47:26.583608+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-01T12:47:26.583608+00:00 → 2026-12-09T12:47:26.583608+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 65/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Claude Code Gainer ML Tracker | main | 2026-12-09T12:36:59Z | 0.17 | failure | NEVER (prune candidate if dormant) |
| masking-policy-lint | fix/gha-tier2-20261209 | 2026-12-09T11:57:29Z | 0.83 | failure | NEVER (prune candidate if dormant) |
| Kalshi snapshot (sports markets cache) | fix/forward-trackers-20261209 | 2026-12-09T10:48:23Z | 1.98 | failure | NEVER (prune candidate if dormant) |
| ALPHA ENGINE - Incubator Strategies | fix/forward-trackers-20261209 | 2026-12-09T10:48:22Z | 1.98 | failure | NEVER (prune candidate if dormant) |
| STOCKSUNIFY2 daily-stocks sync (in-repo ledger) | fix/forward-trackers-20261209 | 2026-12-09T10:48:21Z | 1.98 | failure | NEVER (prune candidate if dormant) |
| Incubator Pipeline  Strategy Graduation | fix/forward-trackers-20261209 | 2026-12-09T10:48:21Z | 1.98 | failure | NEVER (prune candidate if dormant) |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | fix/forward-trackers-20261209 | 2026-12-09T10:48:20Z | 1.99 | failure | NEVER (prune candidate if dormant) |
| Edge stability refresh | fix/forward-trackers-20261209 | 2026-12-09T10:48:19Z | 1.99 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | fix/forward-trackers-20261209 | 2026-12-09T10:48:18Z | 1.99 | failure | NEVER (prune candidate if dormant) |
| Clean Ledger v2 Rebuild | fix/forward-trackers-20261209 | 2026-12-09T10:48:17Z | 1.99 | failure | NEVER (prune candidate if dormant) |

_(+40 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (110 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- Protected Path Guard @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T13:42:38.259182+00:00
- CI Tests @ review/picks-methodology-2026-12-06 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ buffy/gha-hygiene-20261207 — cadence 24.0h, expect resolution by 2026-12-09T17:40:07.760734+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Strategy Exploration (Scheduled) → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 41.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 41.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 41.57h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 41.42h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - actions-failure-guardian — run 48285499223 killed at 1817.0s mid-step `Commit updated status` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 13
  - external residual (13) — the true R7 signal, investigate:
    - run 48280889794 CI Tests — cancelled at 2026-12-09T10:33:06Z (branch main)
    - run 48284271060 Secret Scan (M-043) — cancelled at 2026-12-09T10:45:14Z (branch fix/gha-top-fixes-20261209)
    - run 48284270646 masking-policy-lint — cancelled at 2026-12-09T10:45:14Z (branch fix/gha-top-fixes-20261209)
    - run 48284270812 DB Password Leak Guard — cancelled at 2026-12-09T10:45:15Z (branch fix/gha-top-fixes-20261209)
    - run 48284270894 Tribunal Runtime Gate — cancelled at 2026-12-09T10:45:15Z (branch fix/gha-top-fixes-20261209)
    - run 48284270872 Workflow lint (actionlint) — cancelled at 2026-12-09T10:45:15Z (branch fix/gha-top-fixes-20261209)
    - run 48284270890 Workflow PYTHONPATH Guard — cancelled at 2026-12-09T10:45:16Z (branch fix/gha-top-fixes-20261209)
    - run 48284270748 guard-bare-git-add — cancelled at 2026-12-09T10:45:16Z (branch fix/gha-top-fixes-20261209)
    - run 48285387472 CI Tests — cancelled at 2026-12-09T10:58:03Z (branch main)
    - run 48289033625 CI Tests — cancelled at 2026-12-09T11:18:03Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.9 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 1 (42 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **227** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
