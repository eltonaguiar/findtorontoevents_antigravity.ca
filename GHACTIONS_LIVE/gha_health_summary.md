# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-01T08:49:34.278928+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-23T08:49:34.278928+00:00 → 2026-12-01T08:49:34.278928+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 81/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | main | 2026-12-01T08:41:14Z | 0.14 | failure | yes |
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-01T08:38:34Z | 0.18 | failure | NEVER (prune candidate if dormant) |
| Refresh Movies Databases (50webs + GoDaddy) | main | 2026-12-01T08:37:31Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-01T08:36:41Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| forward observations ingest | main | 2026-12-01T08:36:33Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| CI Tests | ingest-50webs-read | 2026-12-01T06:44:36Z | 2.08 | failure | NEVER (prune candidate if dormant) |
| Gate Config Emit | main | 2026-12-01T05:55:57Z | 2.89 | failure | NEVER (prune candidate if dormant) |
| Sign-Coherence Gate | main | 2026-12-01T05:33:14Z | 3.27 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (12 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Branch Large File Duplicate Guard @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- H-002 PEAD Shadow Collector @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Algorithm Competition Refresh @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- audit3 evidence registry @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Sign-Coherence Gate @ main — cadence 24.0h, expect resolution by 2026-12-01T09:39:29.292451+00:00

- resolved: Deploy Rise of the Claw Dashboard → **resolved_flapping**
- resolved: DB Freshness Guardian → **escalated_still_broken**
- resolved: CI → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 5
  - ALPHA ENGINE - ETF Emitter — run 46593586481 killed at 1818.0s mid-step `Commit ETF picks` — timeout problem, not churn
  - Claude's Test - Portfolio Manager — run 46599549553 killed at 319.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
  - Meta-Strategy Permutation Engine — run 46599460624 killed at 1817.0s mid-step `Commit results` — timeout problem, not churn
  - audit3 ledger — run 46593573447 killed at 926.0s mid-step `Commit ledger (data only, [skip ci])` — timeout problem, not churn
  - crypto intraday sim — run 46598504566 killed at 618.0s mid-step `Commit sim state + forward ledger (data only, [skip ci])` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 7 cancelled run(s) examined (7 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 5 · eviction-shaped: 1 · stack-kill: 0 · pr-close: 0 · external: 1
  - external residual (1) — the true R7 signal, investigate:
    - run 46593633746 Forward Trade Tracking v2 — cancelled at 2026-12-01T07:40:30Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.4 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (35 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - GHA scan job (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Hierarchical Bayesian Edge Update [daily] — SKIPPED(budget): latest-run probe cap reached
  - Honest Kill Switch [daily] — SKIPPED(budget): latest-run probe cap reached
  - Hyro daily (filter + backtest) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Insider Trades Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **281** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
