# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-06T12:40:00.111023+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-28T12:40:00.111023+00:00 → 2026-12-06T12:40:00.111023+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 107/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Rapid Validation Engine | main | 2026-12-06T12:32:41Z | 0.12 | failure | yes |
| Deploy Rise of the Claw Dashboard | main | 2026-12-06T12:31:36Z | 0.14 | failure | yes |
| Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities | main | 2026-12-06T12:29:33Z | 0.17 | failure | yes |
| Copy Trader Intelligence  Scrape + Analyze + Track | fix/bingx-dead-source | 2026-12-06T10:00:11Z | 2.66 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/forward-clock-revert-pandas | 2026-12-06T09:49:41Z | 2.84 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/asset-class-crypto-mistag-producer | 2026-12-06T08:58:08Z | 3.7 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/forward-clock-import | 2026-12-06T08:37:31Z | 4.04 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (29 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- Unified Audit Dashboard @ (none) — cadence 24.0h, expect resolution by 2026-12-06T21:39:43.785142+00:00
- .github/workflows/strategy-exploration.yml @ fix/panel-filename-guard-20261205 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- CI Tests @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- .github/workflows/strategy-exploration.yml @ ci-verify2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00

- resolved: GHA Workflow Census → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 4.86h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 20 cancelled run(s) examined (20 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 1 · stack-kill: 0 · pr-close: 0 · external: 19
  - external residual (19) — the true R7 signal, investigate:
    - run 47629862331 Protected Path Guard — cancelled at 2026-12-06T08:49:42Z (branch main)
    - run 47629989736 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T08:51:03Z (branch main)
    - run 47635882703 Protected Path Guard — cancelled at 2026-12-06T09:58:10Z (branch main)
    - run 47636066574 masking-policy-lint — cancelled at 2026-12-06T10:00:30Z (branch fix/bingx-dead-source)
    - run 47636066435 DB Password Leak Guard — cancelled at 2026-12-06T10:00:31Z (branch fix/bingx-dead-source)
    - run 47636066529 Secret Scan (M-043) — cancelled at 2026-12-06T10:00:31Z (branch fix/bingx-dead-source)
    - run 47636066422 Tribunal Runtime Gate — cancelled at 2026-12-06T10:00:31Z (branch fix/bingx-dead-source)
    - run 47636066527 No stale DB passwords — cancelled at 2026-12-06T10:00:31Z (branch fix/bingx-dead-source)
    - run 47636066505 Workflow lint (actionlint) — cancelled at 2026-12-06T10:00:31Z (branch fix/bingx-dead-source)
    - run 47636066410 Conflict Marker Check — cancelled at 2026-12-06T10:00:32Z (branch fix/bingx-dead-source)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.2 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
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

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **275** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
