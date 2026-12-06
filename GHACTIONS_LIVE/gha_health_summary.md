# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-06T08:39:39.944223+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-28T08:39:39.944223+00:00 → 2026-12-06T08:39:39.944223+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 101/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | fix/panel-guard-oos-script | 2026-12-06T08:38:01Z | 0.03 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/forward-clock-import | 2026-12-06T08:37:31Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-06T08:33:42Z | 0.1 | failure | yes |
| CI Tests | fix/asset-class-label-normalization | 2026-12-06T07:56:44Z | 0.72 | failure | yes |
| CI Tests | buffy/hub-grounding-review-20261206 | 2026-12-06T07:43:34Z | 0.93 | failure | NEVER (prune candidate if dormant) |
| Forward Ledger — daily sync | main | 2026-12-06T06:32:19Z | 2.12 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (30 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- GHA Workflow Census @ fix/gha-census-unbound-arg — cadence 24.0h, expect resolution by 2026-12-06T09:40:26.649975+00:00
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ buffy/gha-index-empty-body-20261204 — cadence 24.0h, expect resolution by 2026-12-06T09:40:26.649975+00:00
- CI Tests @ buffy/gha-silent-mask-critical-20261204 — cadence 24.0h, expect resolution by 2026-12-06T09:40:26.649975+00:00
- CI Tests @ buffy/fix-safe-commit-push-tests-20261204 — cadence 24.0h, expect resolution by 2026-12-06T09:40:26.649975+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: panel-filename-guard → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - [torontoevent.net] Deploy Competition to Live Site — run 47618493178 killed at 1818.0s mid-step `Deploy competition files to torontoevent.net via FTP` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 17 cancelled run(s) examined (17 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 2 · stack-kill: 3 · pr-close: 0 · external: 11
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 3 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (11) — the true R7 signal, investigate:
    - run 47610074041 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T04:51:43Z (branch main)
    - run 47612253219 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T05:20:45Z (branch main)
    - run 47612604387 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T05:23:20Z (branch main)
    - run 47614968178 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T05:51:19Z (branch main)
    - run 47623250887 Protected Path Guard — cancelled at 2026-12-06T07:31:54Z (branch main)
    - run 47623596167 Secret Scan (M-043) — cancelled at 2026-12-06T07:37:03Z (branch fix/intrabar-lane-starvation)
    - run 47623596136 CI Tests — cancelled at 2026-12-06T07:37:16Z (branch fix/intrabar-lane-starvation)
    - run 47624736658 panel-filename-guard — cancelled at 2026-12-06T07:49:35Z (branch main)
    - run 47624736654 Protected Path Guard — cancelled at 2026-12-06T07:49:35Z (branch main)
    - run 47624736595 No stale DB passwords — cancelled at 2026-12-06T07:49:36Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
  - HC Evaluator Parity Test [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Hierarchical Bayesian Edge Update [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **327** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
