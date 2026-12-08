# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-08T04:39:57.356763+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-30T04:39:57.356763+00:00 → 2026-12-08T04:39:57.356763+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 95/300 calls used

## 1. BROKEN NOW (action required)

_None — no workflow is failed with no subsequent success in window._

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (13 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- CI Tests @ fix/asset-class-label-normalization — cadence 24.0h, expect resolution by 2026-12-08T09:39:39.944223+00:00
- CI Tests @ buffy/hub-grounding-review-20261206 — cadence 24.0h, expect resolution by 2026-12-08T09:39:39.944223+00:00
- CI Tests @ fix/forward-clock-revert-pandas — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00
- CI Tests @ fix/asset-class-crypto-mistag-producer — cadence 24.0h, expect resolution by 2026-12-08T13:40:00.111023+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: panel-filename-guard → **escalated_scheduler_dead**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 5.02h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 47961517468 killed at 918.0s mid-step `Commit and push changes` — timeout problem, not churn
  - Non-Crypto A/B Portfolio Tracker — run 47961571266 killed at 618.0s mid-step `Commit results` — timeout problem, not churn
  - gha-health-audit — run 47957092672 killed at 1219.0s mid-step `Commit report (only when content changed)` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 14 cancelled run(s) examined (14 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 2 · stack-kill: 0 · pr-close: 0 · external: 9
  - external residual (9) — the true R7 signal, investigate:
    - run 47972468614 Verification Tests — cancelled at 2026-12-08T02:39:40Z (branch ci/concurrency-writers-61)
    - run 47972468682 Secret Scan (M-043) — cancelled at 2026-12-08T02:39:40Z (branch ci/concurrency-writers-61)
    - run 47981185297 Validation Gates (P0.0h) — cancelled at 2026-12-08T03:49:38Z (branch fix/dsr-basis-reconcile-t_ef8968af)
    - run 47980902929 CI Tests — cancelled at 2026-12-08T03:50:17Z (branch split-t-floor)
    - run 47982648225 CI Tests — cancelled at 2026-12-08T03:56:51Z (branch publish-one-winrate-t_08de36e6)
    - run 47982648039 Tribunal Runtime Gate — cancelled at 2026-12-08T03:56:57Z (branch publish-one-winrate-t_08de36e6)
    - run 47982648248 panel-filename-guard — cancelled at 2026-12-08T03:56:58Z (branch publish-one-winrate-t_08de36e6)
    - run 47982647989 Protected Path Guard — cancelled at 2026-12-08T03:57:01Z (branch publish-one-winrate-t_08de36e6)
    - run 47985559271 Master Automation Scheduler — cancelled at 2026-12-08T04:18:48Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Discord Bot  Persistent [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **345** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
