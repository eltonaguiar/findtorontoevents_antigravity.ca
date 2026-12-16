# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-16T16:39:43.470583+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-08T16:39:43.470583+00:00 → 2026-12-16T16:39:43.470583+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 107/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| DNA Strategy Pipeline | main | 2026-12-16T16:37:44Z | 0.03 | failure | yes |
| SEC EDGAR  Insider Trades & 13F Holdings | main | 2026-12-16T16:36:48Z | 0.05 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Spike Scanner | main | 2026-12-16T16:34:00Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| Deploy Health Watchdog | main | 2026-12-16T16:32:20Z | 0.12 | failure | yes |
| CI Tests | fix/canonical-labels-penny-meme | 2026-12-16T14:35:02Z | 2.08 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (31 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Deals & Freebies  Verify & Refresh @ fix/deals-verify-gates-real — cadence 168.0h, expect resolution by 2026-12-24T05:44:40.134145+00:00
- Schema Drift Audit @ main — cadence 24.0h, expect resolution by 2026-12-17T01:57:51.897218+00:00
- Strategy Exploration (Scheduled) @ main — cadence 24.0h, expect resolution by 2026-12-17T05:44:58.789453+00:00
- 2hour-challenge @ main — cadence 168.0h, expect resolution by 2026-12-29T13:48:55.403742+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-17T13:48:55.403742+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: ETF & Bond Scanner → **resolved_flapping**
- resolved: UEPS Swing Screener Daily → **resolved_flapping**
- resolved: DNA Strategy Pipeline → **resolved_flapping**
- resolved: ML Forward Test 1745 Models → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 213.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 213.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 213.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 213.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Backfill Missing Audit Trail Sources — run 49798517319 killed at 1819.0s mid-step `Run backfill for missing sources` — timeout problem, not churn
  - Backfill Missing Audit Trail Sources — run 49821948461 killed at 1820.0s mid-step `Run backfill for missing sources` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 18 cancelled run(s) examined (18 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 1 · stack-kill: 6 · pr-close: 0 · external: 9
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 6 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (9) — the true R7 signal, investigate:
    - run 49811272022 Conflict Marker Check — cancelled at 2026-12-16T13:46:19Z (branch fix/2394-spike-scanner-php8-bind-param)
    - run 49824858422 panel-filename-guard — cancelled at 2026-12-16T14:51:59Z (branch main)
    - run 49844113143 No stale DB passwords — cancelled at 2026-12-16T16:18:11Z (branch main)
    - run 49844113210 F821 undefined names — cancelled at 2026-12-16T16:18:11Z (branch main)
    - run 49844113104 panel-filename-guard — cancelled at 2026-12-16T16:18:12Z (branch main)
    - run 49844113222 Conflict Marker Check — cancelled at 2026-12-16T16:18:13Z (branch main)
    - run 49846250773 Conflict Marker Check — cancelled at 2026-12-16T16:28:39Z (branch fix/strategy-exploration-freshness-guard)
    - run 49846250745 Workflow lint (actionlint) — cancelled at 2026-12-16T16:28:40Z (branch fix/strategy-exploration-freshness-guard)
    - run 49847920062 Conflict Marker Check — cancelled at 2026-12-16T16:35:22Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **336** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
