# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-04T04:39:37.511403+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-26T04:39:37.511403+00:00 → 2026-12-04T04:39:37.511403+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 125/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-04T04:38:24Z | 0.02 | failure | yes |
| CI Tests | main | 2026-12-04T04:35:56Z | 0.06 | failure | yes |
| CI Tests | fix/gha-commit-contention-and-silent-failures | 2026-12-04T04:31:43Z | 0.13 | failure | yes |
| Index All Creator Content | main | 2026-12-04T03:55:46Z | 0.73 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (16 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/bt-import-producer-auth-dedupe — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary-timeout — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-cred-resolution — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-trades-marker-schema-agnostic — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00

- resolved: Optimize Score Thresholds → **resolved_flapping**
- resolved: ETF Trend Forward Clock (month-end) → **resolved_flapping**
- resolved: Refresh Movies Databases (50webs + GoDaddy) → **resolved_flapping**
- resolved: Regime Terminal  HMM Live Scanner → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 5
  - Conflict Marker Check — run 47240766091 killed at 367.0s mid-step `?` — timeout problem, not churn
  - DB Password Leak Guard — run 47241789283 killed at 303.0s mid-step `?` — timeout problem, not churn
  - Live Picks Tracker — run 47252185634 killed at 1818.0s mid-step `Commit dashboard` — timeout problem, not churn
  - Pick Monitor & Price Validator (30min) — run 47266820914 killed at 617.0s mid-step `Commit any fixes` — timeout problem, not churn
  - Signal Recorder — run 47246881246 killed at 1819.0s mid-step `Commit data` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 29 cancelled run(s) examined (29 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 5 · eviction-shaped: 4 · stack-kill: 1 · pr-close: 0 · external: 19
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 1 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (19) — the true R7 signal, investigate:
    - run 47239965293 Master Automation Scheduler — cancelled at 2026-12-04T01:01:54Z (branch main)
    - run 47239943543 Deploy FindCryptoPairs to FTP — cancelled at 2026-12-04T01:07:30Z (branch main)
    - run 47239598146 crypto intraday sim — cancelled at 2026-12-04T01:08:13Z (branch main)
    - run 47241136974 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-04T01:13:10Z (branch main)
    - run 47240766423 Secret Scan (M-043) — cancelled at 2026-12-04T01:13:40Z (branch hub/buffy-prereg-trendvol)
    - run 47241193910 Verification Tests — cancelled at 2026-12-04T01:13:50Z (branch main)
    - run 47241193781 No stale DB passwords — cancelled at 2026-12-04T01:15:32Z (branch main)
    - run 47240766096 Tribunal Runtime Gate — cancelled at 2026-12-04T01:15:52Z (branch hub/buffy-prereg-trendvol)
    - run 47240488962 CI Tests — cancelled at 2026-12-04T01:17:58Z (branch deepseek/live-pnl-split-adjust-20261204)
    - run 47240766274 CI Tests — cancelled at 2026-12-04T01:18:36Z (branch hub/buffy-prereg-trendvol)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forex Smart Picks Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**1** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **344** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
