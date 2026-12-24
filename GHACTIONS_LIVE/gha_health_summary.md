# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-24T16:39:41.250950+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-16T16:39:41.250950+00:00 → 2026-12-24T16:39:41.250950+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 117/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-24T16:06:23Z | 0.56 | failure | NEVER (prune candidate if dormant) |
| Check Streamer Live Status | main | 2026-12-24T16:00:12Z | 0.66 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-24T15:56:22Z | 0.72 | failure | NEVER (prune candidate if dormant) |
| SEC EDGAR  Insider Trades & 13F Holdings | main | 2026-12-24T14:24:19Z | 2.26 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | feat/monitor-diagnosis | 2026-12-24T14:17:39Z | 2.37 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (11 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- DB Sync: findtorontoevents.ca  torontoevent.net @ main — cadence 24.0h, expect resolution by 2026-12-24T17:53:18.727011+00:00
- Statistical Rigor Validation - Thousands of Signals @ main — cadence 24.0h, expect resolution by 2026-12-25T01:49:11.113965+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-25T09:40:01.197968+00:00
- Alpha Engine  Daily Picks @ main — cadence 168.0h, expect resolution by 2027-01-07T01:48:18.437464+00:00
- CI Tests @ fix/pages-deploy-twirp-index-backoff — cadence 24.0h, expect resolution by 2026-12-26T09:39:50.345546+00:00

- resolved: Meta-Strategy Permutation Engine → **resolved_flapping**
- resolved: Sidecar Status Markdown Update → **resolved_flapping**
- resolved: Deploy Health Watchdog → **resolved_flapping**
- resolved: Rapid Validation Engine → **resolved_flapping**
- resolved: Signal Quality Monitor → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 405.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 405.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 405.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 405.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 23 cancelled run(s) examined (23 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 4 · stack-kill: 4 · pr-close: 0 · external: 15
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 4 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (15) — the true R7 signal, investigate:
    - run 51599748537 masking-policy-lint — cancelled at 2026-12-24T13:59:20Z (branch feat/monitor-diagnosis)
    - run 51599748423 Workflow PYTHONPATH Guard — cancelled at 2026-12-24T13:59:21Z (branch feat/monitor-diagnosis)
    - run 51599748523 DB Password Leak Guard — cancelled at 2026-12-24T13:59:21Z (branch feat/monitor-diagnosis)
    - run 51599748406 panel-filename-guard — cancelled at 2026-12-24T13:59:21Z (branch feat/monitor-diagnosis)
    - run 51599748400 No stale DB passwords — cancelled at 2026-12-24T13:59:21Z (branch feat/monitor-diagnosis)
    - run 51599748619 Workflow lint (actionlint) — cancelled at 2026-12-24T13:59:21Z (branch feat/monitor-diagnosis)
    - run 51603166956 Literal Secret Ratchet — cancelled at 2026-12-24T14:19:08Z (branch main)
    - run 51603166921 Workflow PYTHONPATH Guard — cancelled at 2026-12-24T14:19:08Z (branch main)
    - run 51603166732 Conflict Marker Check — cancelled at 2026-12-24T14:19:10Z (branch main)
    - run 51603166902 Fix Survival — cancelled at 2026-12-24T14:19:10Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.9 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (47 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Decile Separation Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FC API Hotfix (3 domains) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**7** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **338** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
