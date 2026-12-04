# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-04T08:40:26.649975+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-26T08:40:26.649975+00:00 → 2026-12-04T08:40:26.649975+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 121/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-04T08:37:10Z | 0.05 | failure | yes |
| Refresh Movies Databases (50webs + GoDaddy) | main | 2026-12-04T08:27:30Z | 0.22 | failure | NEVER (prune candidate if dormant) |
| CI Tests | hermes/restore-missing-hub-harnesses | 2026-12-04T08:08:41Z | 0.53 | failure | NEVER (prune candidate if dormant) |
| Enhanced ML Crypto Train & Predict | main | 2026-12-04T07:53:55Z | 0.78 | failure | NEVER (prune candidate if dormant) |
| GHA Workflow Census | main | 2026-12-04T07:53:03Z | 0.79 | failure | NEVER (prune candidate if dormant) |
| GHA Workflow Census | fix/gha-census-unbound-arg | 2026-12-04T07:07:04Z | 1.56 | failure | NEVER (prune candidate if dormant) |
| Strategy Genome Evolution | fix/gha-commit-contention-and-silent-failures | 2026-12-04T05:41:53Z | 2.98 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/gha-commit-contention-and-silent-failures | 2026-12-04T05:33:32Z | 3.12 | failure | NEVER (prune candidate if dormant) |
| CI Tests | buffy/gha-index-empty-body-20261204 | 2026-12-04T05:23:08Z | 3.29 | failure | NEVER (prune candidate if dormant) |
| CI Tests | buffy/gha-silent-mask-critical-20261204 | 2026-12-04T05:22:58Z | 3.29 | failure | NEVER (prune candidate if dormant) |

_(+1 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (19 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/gha-retry-5xx-and-autostash — cadence 24.0h, expect resolution by 2026-12-04T13:52:23.328770+00:00
- CI Tests @ fix/qa-ledger-demoted-and-fresh-window — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ buffy/auc-fix-survivorship-20261202 — cadence 24.0h, expect resolution by 2026-12-04T21:43:04.171196+00:00
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 4.24h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 27 cancelled run(s) examined (27 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 7 · stack-kill: 5 · pr-close: 0 · external: 15
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 5 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (15) — the true R7 signal, investigate:
    - run 47272106148 CI Tests — cancelled at 2026-12-04T05:16:49Z (branch theorylab/gha-alpha-ml-softgreen-vet)
    - run 47272701534 CI Tests — cancelled at 2026-12-04T05:25:10Z (branch theorylab/gha-digest-live-failures-clean)
    - run 47273736323 Secret Scan (M-043) — cancelled at 2026-12-04T05:26:28Z (branch fix/gha-commit-contention-and-silent-failures)
    - run 47273736145 CI Tests — cancelled at 2026-12-04T05:26:42Z (branch fix/gha-commit-contention-and-silent-failures)
    - run 47273648320 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T05:27:29Z (branch main)
    - run 47277175897 Secret Scan (M-043) — cancelled at 2026-12-04T05:55:10Z (branch buffy/gha-digest-live-only-20261204b)
    - run 47277175916 CI Tests — cancelled at 2026-12-04T05:55:26Z (branch buffy/gha-digest-live-only-20261204b)
    - run 47277865893 Secret Scan (M-043) — cancelled at 2026-12-04T06:02:21Z (branch kilo/gha-ct-structural-fix)
    - run 47282662511 DB Sync: findtorontoevents.ca  torontoevent.net — cancelled at 2026-12-04T06:37:00Z (branch main)
    - run 47288608877 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T07:25:40Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Futures Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
  - GHA scan job (reusable) [unknown] — SKIPPED(budget): latest-run probe cap reached
  - Growth Stock Screener Daily [weekly] — SKIPPED(budget): latest-run probe cap reached
  - guard-ops-workflows [daily] — SKIPPED(budget): latest-run probe cap reached
  - H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - H-103 Forward Logger [monthly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **379** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
