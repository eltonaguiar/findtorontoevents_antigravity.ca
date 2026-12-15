# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-15T04:44:58.789453+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-07T04:44:58.789453+00:00 → 2026-12-15T04:44:58.789453+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 103/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| MySQL Stale OPEN Picks Resolver | main | 2026-12-15T04:37:32Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-15T04:33:25Z | 0.19 | failure | yes |
| Self-Optimizing Trading Bot - Auto-Validates & Tweaks | main | 2026-12-15T04:33:44Z | 0.19 | failure | yes |
| Live Trading Bot - Canada Edition | main | 2026-12-15T04:32:53Z | 0.2 | failure | yes |
| Live Trading Bot | main | 2026-12-15T04:32:38Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Schema Drift Audit | main | 2026-12-15T04:32:37Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Check Streamer Live Status | main | 2026-12-15T03:56:51Z | 0.8 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | main | 2026-12-15T02:21:32Z | 2.39 | failure | NEVER (prune candidate if dormant) |
| Goldmine Tracker - Archive & Maintain | main | 2026-12-15T01:30:48Z | 3.24 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (28 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 🧠 Smart Money Intelligence @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 177.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 177.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 177.53h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 177.38h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Backfill Missing Audit Trail Sources — run 49433771730 killed at 1822.0s mid-step `Run backfill for missing sources` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 16 cancelled run(s) examined (16 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 2 · stack-kill: 2 · pr-close: 0 · external: 11
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 2 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (11) — the true R7 signal, investigate:
    - run 49442411798 No stale DB passwords — cancelled at 2026-12-15T01:56:08Z (branch main)
    - run 49442412098 F821 undefined names — cancelled at 2026-12-15T01:56:08Z (branch main)
    - run 49446238292 F821 undefined names — cancelled at 2026-12-15T02:24:41Z (branch feat/label-normalizer-readers-first)
    - run 49446238242 Validation Gates (P0.0h) — cancelled at 2026-12-15T02:24:47Z (branch feat/label-normalizer-readers-first)
    - run 49450719290 No stale DB passwords — cancelled at 2026-12-15T02:55:06Z (branch main)
    - run 49450719006 panel-filename-guard — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49450719019 Conflict Marker Check — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49450718974 Consistency Guards — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49450718981 F821 undefined names — cancelled at 2026-12-15T02:55:07Z (branch main)
    - run 49452657519 Consistency Guards — cancelled at 2026-12-15T03:19:15Z (branch feat/r10-correlation-guard)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **292** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
