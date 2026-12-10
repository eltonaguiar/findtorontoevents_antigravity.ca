# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-10T04:44:40.134145+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-02T04:44:40.134145+00:00 → 2026-12-10T04:44:40.134145+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 117/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| CI Tests | main | 2026-12-10T04:38:46Z | 0.1 | failure | yes |
| [torontoevent.net] Deploy Competition to Live Site | main | 2026-12-10T04:32:58Z | 0.2 | failure | yes |
| Blacklist Reconciler (cross-check vs live systems) | main | 2026-12-10T04:32:30Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| DNA Genome Daily Pipeline | main | 2026-12-10T04:32:18Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| CI Tests | perf/meme-scanner-hourly-scan | 2026-12-10T04:30:08Z | 0.24 | failure | NEVER (prune candidate if dormant) |
| Deals & Freebies  Verify & Refresh | fix/deals-verify-gates-real | 2026-12-10T03:22:13Z | 1.37 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/audit-duplicates | 2026-12-10T02:47:59Z | 1.94 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/meme-stats-scope-freshness | 2026-12-10T02:46:26Z | 1.97 | failure | NEVER (prune candidate if dormant) |
| CI Tests | feat/fix-survival-gate | 2026-12-10T02:32:35Z | 2.2 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | feat/fix-survival-gate | 2026-12-10T02:24:04Z | 2.34 | failure | NEVER (prune candidate if dormant) |

_(+3 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Meme Coin Scanner v2  Fixed & Monitored | main | 9/15 | Print stats | infra 0 / bug 2 |
| Fix Survival | main | 6/15 | Every validated fix must still be in the tree | infra 0 / bug 2 |

**R2 monitor-next-run (105 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ fix/f821-np-htf-logger-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ fix/f821-pd-import-2026-12-08 — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00
- CI Tests @ kanban/t_0e9d498d-prereg-bar-registry — cadence 24.0h, expect resolution by 2026-12-10T09:40:02.033092+00:00

- resolved: ML Battleground Daily Retrain → **resolved_flapping**
- resolved: [torontoevent.net] Run Backtests & Deploy Dashboards → **resolved_flapping**
- resolved: Meme Coin Scanner v2  Fixed & Monitored → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 57.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 57.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 57.52h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 57.37h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds — 0.42h running (p90 0.1h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Claude's Test - Portfolio Manager — run 48459905092 killed at 318.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
  - Picks-Now Live PnL (hourly) — run 48457677915 killed at 918.0s mid-step `Push data commit` — timeout problem, not churn
  - guard-bare-git-add — run 48464776421 killed at 304.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 21 cancelled run(s) examined (21 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 1 · stack-kill: 5 · pr-close: 0 · external: 12
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 5 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (12) — the true R7 signal, investigate:
    - run 48456052891 Fix Survival — cancelled at 2026-12-10T02:23:42Z (branch main)
    - run 48456052831 CI Tests — cancelled at 2026-12-10T02:39:11Z (branch main)
    - run 48458400928 Conflict Marker Check — cancelled at 2026-12-10T02:40:47Z (branch chore/survival-entry-audit-duplicates)
    - run 48459402900 Conflict Marker Check — cancelled at 2026-12-10T02:48:52Z (branch main)
    - run 48459084495 Workflow lint (actionlint) — cancelled at 2026-12-10T02:53:40Z (branch main)
    - run 48458158307 CI Tests — cancelled at 2026-12-10T02:58:48Z (branch main)
    - run 48460744295 Literal Secret Ratchet — cancelled at 2026-12-10T02:58:54Z (branch main)
    - run 48464776436 Workflow PYTHONPATH Guard — cancelled at 2026-12-10T03:29:46Z (branch fix/deals-error-annotations)
    - run 48464776349 Conflict Marker Check — cancelled at 2026-12-10T03:29:48Z (branch fix/deals-error-annotations)
    - run 48464776416 Workflow lint (actionlint) — cancelled at 2026-12-10T03:29:48Z (branch fix/deals-error-annotations)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.4 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (43 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Vetted Master-Picks [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **397** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
