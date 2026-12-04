# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-04T01:24:08.446382+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-26T01:24:08.446382+00:00 → 2026-12-04T01:24:08.446382+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Regime Terminal  HMM Live Scanner | main | 2026-12-04T01:22:43Z | 0.02 | failure | yes |
| ETF Trend Forward Clock (month-end) | main | 2026-12-04T00:02:13Z | 1.37 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (16 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/bt-import-producer-auth-dedupe — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary-timeout — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-summary — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-import-cred-resolution — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00
- CI Tests @ fix/bt-trades-marker-schema-agnostic — cadence 24.0h, expect resolution by 2026-12-04T05:47:54.830910+00:00

- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **resolved_flapping**
- resolved: Kalshi snapshot (sports markets cache) → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 11
  - Discord Bot  Persistent — 2.66h running (p90 n/a)
  - Tribunal Runtime Gate — 0.18h running (p90 0.01h)
  - Live Picks Tracker — 0.16h running (p90 0.02h)
  - Picks-Now Live PnL (hourly) — 0.16h running (p90 0.08h)
  - Meme Coin Scanner v2  Fixed & Monitored — 0.14h running (p90 0.02h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Conflict Marker Check — run 47240766091 killed at 367.0s mid-step `?` — timeout problem, not churn
  - DB Password Leak Guard — run 47241789283 killed at 303.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 36 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 2 · stack-kill: 2 · pr-close: 0 · external: 30
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (30) — the true R7 signal, investigate:
    - run 47206965234 Secret Scan (M-043) — cancelled at 2026-12-03T21:30:16Z (branch hub/buffy-prereg-trendvol)
    - run 47206965058 CI Tests — cancelled at 2026-12-03T21:30:32Z (branch hub/buffy-prereg-trendvol)
    - run 47229101929 CI Tests — cancelled at 2026-12-03T23:40:19Z (branch hub/buffy-prereg-trendvol)
    - run 47229700641 Secret Scan (M-043) — cancelled at 2026-12-03T23:42:35Z (branch hub/buffy-prereg-trendvol)
    - run 47229699673 Tribunal Runtime Gate — cancelled at 2026-12-03T23:42:47Z (branch hub/buffy-prereg-trendvol)
    - run 47229701227 Verification Tests — cancelled at 2026-12-03T23:42:47Z (branch hub/buffy-prereg-trendvol)
    - run 47229796266 CI Tests — cancelled at 2026-12-03T23:45:36Z (branch hub/buffy-prereg-trendvol)
    - run 47230219269 CI Tests — cancelled at 2026-12-03T23:53:15Z (branch hub/buffy-prereg-trendvol)
    - run 47233986972 Tribunal Runtime Gate — cancelled at 2026-12-04T00:11:09Z (branch subq/ml-scan-2026-12-03)
    - run 47233986932 Secret Scan (M-043) — cancelled at 2026-12-04T00:11:09Z (branch subq/ml-scan-2026-12-03)
    - _(+10 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forex Smart Picks Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - FRED Macro Refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **265** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
