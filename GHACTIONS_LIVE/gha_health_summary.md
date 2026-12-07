# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-07T16:40:07.760734+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-29T16:40:07.760734+00:00 → 2026-12-07T16:40:07.760734+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 93/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | review/picks-methodology-2026-12-06 | 2026-12-07T16:36:18Z | 0.06 | failure | yes |
| CI Tests | main | 2026-12-07T16:30:33Z | 0.16 | failure | yes |
| Protected Path Guard | review/picks-methodology-2026-12-06 | 2026-12-07T16:29:47Z | 0.17 | failure | NEVER (prune candidate if dormant) |
| HC Evaluator Parity Test | main | 2026-12-07T16:26:10Z | 0.23 | failure | NEVER (prune candidate if dormant) |
| CI Tests | buffy/gha-hygiene-20261207 | 2026-12-07T16:23:41Z | 0.27 | failure | NEVER (prune candidate if dormant) |
| Unified Audit Dashboard | main | 2026-12-07T15:03:51Z | 1.6 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | strategy-exploration-round2 | 2026-12-07T14:02:06Z | 2.63 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (17 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ fix/forward-clock-import — cadence 24.0h, expect resolution by 2026-12-07T17:39:30.305765+00:00
- CI Tests @ oos-fanout-2026-12-05 — cadence 24.0h, expect resolution by 2026-12-07T17:39:30.305765+00:00
- panel-filename-guard @ oos-fanout-2026-12-05 — cadence 24.0h, expect resolution by 2026-12-07T17:39:30.305765+00:00
- CI Tests @ fix/asset-class-label-normalization — cadence 24.0h, expect resolution by 2026-12-08T09:39:39.944223+00:00

- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**
- resolved: .github/workflows/strategy-exploration.yml → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 4.4h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 13 cancelled run(s) examined (13 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 2 · stack-kill: 2 · pr-close: 0 · external: 9
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (9) — the true R7 signal, investigate:
    - run 47812964087 Protected Path Guard — cancelled at 2026-12-07T11:44:00Z (branch main)
    - run 47816531021 Verification Tests — cancelled at 2026-12-07T12:06:53Z (branch main)
    - run 47816531011 Protected Path Guard — cancelled at 2026-12-07T12:06:56Z (branch main)
    - run 47819554881 Master Automation Scheduler — cancelled at 2026-12-07T12:23:42Z (branch main)
    - run 47823417785 Verification Tests — cancelled at 2026-12-07T12:46:53Z (branch main)
    - run 47846920669 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T14:54:15Z (branch main)
    - run 47847383685 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T14:56:46Z (branch main)
    - run 47864696246 Master Automation Scheduler — cancelled at 2026-12-07T16:18:55Z (branch main)
    - run 47865911807 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-07T16:25:01Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **249** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
