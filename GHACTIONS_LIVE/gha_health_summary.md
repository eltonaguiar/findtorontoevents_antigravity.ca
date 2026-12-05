# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-05T16:39:30.305765+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-27T16:39:30.305765+00:00 → 2026-12-05T16:39:30.305765+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 103/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| QA Market Validation | main | 2026-12-05T16:26:31Z | 0.22 | failure | yes |
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-05T15:55:40Z | 0.73 | failure | yes |
| CI Tests | fix/gha-commit-contention-and-silent-failures | 2026-12-05T15:44:08Z | 0.92 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/forward-clock-import | 2026-12-05T15:10:00Z | 1.49 | failure | NEVER (prune candidate if dormant) |
| panel-filename-guard | fix/forward-clock-import | 2026-12-05T15:03:18Z | 1.6 | failure | NEVER (prune candidate if dormant) |
| CI Tests | oos-fanout-2026-12-05 | 2026-12-05T15:03:46Z | 1.6 | failure | NEVER (prune candidate if dormant) |
| panel-filename-guard | oos-fanout-2026-12-05 | 2026-12-05T14:58:03Z | 1.69 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | main | 2026-12-05T12:52:16Z | 3.79 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (34 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- Validation Gates (P0.0h) @ investigate-litellm-port-conflict — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ fix/gha-commit-contention-and-silent-failures — cadence 24.0h, expect resolution by 2026-12-06T05:39:37.511403+00:00

- resolved: Refresh Movies Databases (50webs + GoDaddy) → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: Enhanced ML Crypto Train & Predict → **resolved_flapping**
- resolved: GHA Workflow Census → **resolved_flapping**
- resolved: gha-quality-framework → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Update Creator News — 0.04h running (p90 0.01h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - ML Battleground System F (Claws of Doom) — run 47536985999 killed at 318.0s mid-step `Commit synced data` — timeout problem, not churn
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 47535237280 killed at 919.0s mid-step `Commit and push changes` — timeout problem, not churn
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 47541094766 killed at 918.0s mid-step `Commit and push changes` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 18 cancelled run(s) examined (18 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 1 · stack-kill: 3 · pr-close: 0 · external: 11
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 3 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (11) — the true R7 signal, investigate:
    - run 47521716820 STOCKSUNIFY2 Ledger Port (in-repo) — cancelled at 2026-12-05T13:00:18Z (branch main)
    - run 47523348427 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T13:11:09Z (branch main)
    - run 47530253121 CI Tests — cancelled at 2026-12-05T14:27:54Z (branch fix/forward-tracker-missing-cache)
    - run 47531234675 No stale DB passwords — cancelled at 2026-12-05T14:33:58Z (branch main)
    - run 47534919387 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T15:17:08Z (branch main)
    - run 47535867900 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T15:27:03Z (branch main)
    - run 47536471245 CI Tests — cancelled at 2026-12-05T15:35:32Z (branch fix/gha-commit-contention-and-silent-failures)
    - run 47538267404 No stale DB passwords — cancelled at 2026-12-05T15:48:06Z (branch main)
    - run 47538267408 panel-filename-guard — cancelled at 2026-12-05T15:48:07Z (branch main)
    - run 47538279468 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T15:51:51Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.5 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.9 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DB Sync: findtorontoevents.ca  torontoevent.net [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deals & Freebies  Verify & Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Decile Separation Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**12** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **348** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
