# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-25T00:48:38.496086+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-17T00:48:38.496086+00:00 → 2026-12-25T00:48:38.496086+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 125/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-25T00:44:04Z | 0.08 | failure | NEVER (prune candidate if dormant) |
| DB sync: reap temp PHP scripts | main | 2026-12-25T00:41:37Z | 0.12 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-25T00:40:46Z | 0.13 | failure | NEVER (prune candidate if dormant) |
| Deploy Battleground to FTP | main | 2026-12-25T00:18:50Z | 0.5 | failure | NEVER (prune candidate if dormant) |
| Deploy FC API Hotfix (3 domains) | main | 2026-12-25T00:05:54Z | 0.71 | failure | NEVER (prune candidate if dormant) |
| Deploy FindCryptoPairs to FTP | main | 2026-12-25T00:03:42Z | 0.75 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-25T00:01:36Z | 0.78 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/db-tmp-script-reaper | 2026-12-24T23:51:51Z | 0.95 | failure | NEVER (prune candidate if dormant) |
| Run Backtests & Deploy Dashboards | main | 2026-12-24T23:41:17Z | 1.12 | failure | NEVER (prune candidate if dormant) |
| [torontoevent.net] Run Backtests & Deploy Dashboards | main | 2026-12-24T23:40:34Z | 1.13 | failure | NEVER (prune candidate if dormant) |

_(+40 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (57 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-25T01:49:11.113965+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- CI Tests @ fix/goldmine-non-json-retry — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00
- DB Sync: findtorontoevents.ca  torontoevent.net @ fix/db-sync-verify-retry-and-stale-tmp — cadence 24.0h, expect resolution by 2026-12-26T13:41:03.369971+00:00

- resolved: Alpha Engine  Daily Picks → **resolved_flapping**
- resolved: Crypto Winner Scanner  Auto Scan → **resolved_flapping**
- resolved: Check Streamer Live Status → **resolved_flapping**
- resolved: actions-failure-guardian → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 413.61h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 413.61h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 413.59h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 413.44h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 0.32h running (p90 0.09h)
  - [torontoevent.net] Spike Scanner — 0.07h running (p90 0.02h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 38 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 4 · stack-kill: 30 · pr-close: 0 · external: 4
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 30 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (4) — the true R7 signal, investigate:
    - run 51679891755 panel-filename-guard — cancelled at 2026-12-24T22:39:42Z (branch main)
    - run 51677886061 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-24T23:06:02Z (branch main)
    - run 51680141197 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-24T23:38:42Z (branch main)
    - run 51685848379 [torontoevent.net] Deploy Competition to Live Site — cancelled at 2026-12-25T00:09:19Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.9 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 2 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Live Cache-Header Guard (50webs) [daily] — NEVER RUN with live trigger (daily) — dead trigger or broken filter
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **253** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
