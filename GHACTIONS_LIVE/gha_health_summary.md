# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-02T20:43:04.171196+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-24T20:43:04.171196+00:00 → 2026-12-02T20:43:04.171196+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 95/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-02T20:36:24Z | 0.11 | failure | yes |
| CI Tests | fix/qa-ledger-demoted-and-fresh-window | 2026-12-02T18:36:11Z | 2.11 | failure | NEVER (prune candidate if dormant) |
| CI Tests | buffy/auc-fix-survivorship-20261202 | 2026-12-02T18:21:06Z | 2.37 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (15 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Branch Large File Duplicate Guard @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- H-002 PEAD Shadow Collector @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Algorithm Competition Refresh @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- audit3 evidence registry @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- CI Tests @ ingest-50webs-read — cadence 24.0h, expect resolution by 2026-12-03T09:49:34.278928+00:00

- resolved: Kalshi snapshot (sports markets cache) → **resolved_flapping**
- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **resolved_flapping**
- resolved: QA Market Validation → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 2.38h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - AsterDEX Paper Trading — run 46962890318 killed at 738.0s mid-step `Deploy dashboard to FTP` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 1 · stack-kill: 4 · pr-close: 0 · external: 8
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 4 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (8) — the true R7 signal, investigate:
    - run 46919115402 CI Tests — cancelled at 2026-12-02T15:52:35Z (branch buffy/rescue-tmp-gha-20261202)
    - run 46937165687 Secret Scan (M-043) — cancelled at 2026-12-02T18:18:48Z (branch fix/asterdex-daily-summary-cron)
    - run 46938329750 Secret Scan (M-043) — cancelled at 2026-12-02T18:19:53Z (branch fix/asterdex-daily-summary-cron)
    - run 46940415706 No stale DB passwords — cancelled at 2026-12-02T18:28:50Z (branch hermes/gha-alpha-live-queue-20261202)
    - run 46940578380 CI Tests — cancelled at 2026-12-02T18:29:40Z (branch main)
    - run 46940578458 QA Market Validation — cancelled at 2026-12-02T18:31:06Z (branch main)
    - run 46941117297 Tribunal Runtime Gate — cancelled at 2026-12-02T18:32:02Z (branch hermes/gha-commit-timeout-bounds-20261202)
    - run 46941286888 Secret Scan (M-043) — cancelled at 2026-12-02T18:34:24Z (branch hermes/gha-stagger-guards-20261202)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **291** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
