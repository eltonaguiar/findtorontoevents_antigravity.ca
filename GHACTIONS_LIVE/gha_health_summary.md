# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-06T20:39:36.718865+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-28T20:39:36.718865+00:00 → 2026-12-06T20:39:36.718865+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 103/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Regime Terminal  HMM Live Scanner | main | 2026-12-06T20:30:19Z | 0.15 | failure | yes |
| Deploy Rise of the Claw Dashboard | fix/pages-artifact-dedupe-on-rerun | 2026-12-06T19:37:50Z | 1.03 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (28 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- Unified Audit Dashboard @ (none) — cadence 24.0h, expect resolution by 2026-12-06T21:39:43.785142+00:00
- .github/workflows/strategy-exploration.yml @ fix/panel-filename-guard-20261205 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- CI Tests @ strategy-exploration-round2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00
- .github/workflows/strategy-exploration.yml @ ci-verify2 — cadence 24.0h, expect resolution by 2026-12-07T09:39:02.970808+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Analyst Tracker  Top 20 Crypto Analysts — run 47685653725 killed at 606.0s mid-step `Run actions/setup-python@v6` — timeout problem, not churn
  - [torontoevent.net] Deploy Competition to Live Site — run 47691185615 killed at 1817.0s mid-step `Deploy competition files to torontoevent.net via FTP` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 18 cancelled run(s) examined (18 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 3 · stack-kill: 4 · pr-close: 0 · external: 9
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 4 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (9) — the true R7 signal, investigate:
    - run 47672440362 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T16:23:00Z (branch main)
    - run 47676605191 Protected Path Guard — cancelled at 2026-12-06T17:02:54Z (branch main)
    - run 47676605119 Verification Tests — cancelled at 2026-12-06T17:02:55Z (branch main)
    - run 47680271940 Protected Path Guard — cancelled at 2026-12-06T17:38:48Z (branch main)
    - run 47684041863 Deploy Rise of the Claw Dashboard — cancelled at 2026-12-06T18:53:48Z (branch main)
    - run 47687771102 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T18:54:27Z (branch main)
    - run 47689971938 CI Tests — cancelled at 2026-12-06T19:15:30Z (branch buffy/hub-headline-source-20261206)
    - run 47697254339 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T20:26:16Z (branch main)
    - run 47697614958 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-06T20:30:13Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **249** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
