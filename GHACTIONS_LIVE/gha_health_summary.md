# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-10T16:42:25.843253+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-02T16:42:25.843253+00:00 → 2026-12-10T16:42:25.843253+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| QA Market Validation | main | 2026-12-10T16:35:24Z | 0.12 | failure | yes |
| F821 undefined names | fix/admin-key-sweep-20261210 | 2026-12-10T15:52:58Z | 0.82 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/cross-aggregator-unmask | 2026-12-10T15:25:05Z | 1.29 | failure | yes |
| Rapid Validation Engine | fix/cross-aggregator-unmask | 2026-12-10T15:24:31Z | 1.3 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/_dynamic-runner-template.yml | fix/battleground-ftp-change-detection-20261210 | 2026-12-10T15:07:07Z | 1.59 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/_dynamic-runner-template.yml | feat/gha-log-archive-20261210 | 2026-12-10T14:47:28Z | 1.92 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (96 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ fix/gha-scheduled-failures-20261208 — cadence 24.0h, expect resolution by 2026-12-10T17:39:41.735314+00:00
- Automated Reporting @ fix/gha-scheduled-failures-20261208 — cadence 24.0h, expect resolution by 2026-12-10T17:39:41.735314+00:00
- KIMI_FEB172026 - Live Trading System @ fix/gha-scheduled-failures-20261208 — cadence 24.0h, expect resolution by 2026-12-10T17:39:41.735314+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: DNA Genome Daily Pipeline → **resolved_flapping**
- resolved: QA Market Validation → **resolved_flapping**
- resolved: Rapid Validation Engine → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 69.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 69.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 69.48h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 69.33h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Claude's Test - Portfolio Manager — run 48585751942 killed at 321.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
  - Picks-Now Live PnL (hourly) — run 48580318861 killed at 919.0s mid-step `Refresh live PnL (mark-to-market)` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 78 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 3 · stack-kill: 53 · pr-close: 0 · external: 20
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 53 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (20) — the true R7 signal, investigate:
    - run 48571170757 CI Tests — cancelled at 2026-12-10T14:46:15Z (branch main)
    - run 48571793508 Fix Survival — cancelled at 2026-12-10T14:46:25Z (branch main)
    - run 48571793526 No stale DB passwords — cancelled at 2026-12-10T14:46:26Z (branch main)
    - run 48571793578 panel-filename-guard — cancelled at 2026-12-10T14:46:27Z (branch main)
    - run 48571793876 F821 undefined names — cancelled at 2026-12-10T14:46:28Z (branch main)
    - run 48572539775 panel-filename-guard — cancelled at 2026-12-10T14:50:27Z (branch main)
    - run 48572539581 F821 undefined names — cancelled at 2026-12-10T14:50:28Z (branch main)
    - run 48573763963 Conflict Marker Check — cancelled at 2026-12-10T14:55:35Z (branch fix/silent-ratchet-stable-keys)
    - run 48574702743 Conflict Marker Check — cancelled at 2026-12-10T15:00:12Z (branch main)
    - run 48573763996 Consistency Guards — cancelled at 2026-12-10T15:00:32Z (branch fix/silent-ratchet-stable-keys)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.4 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.2 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.5 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deals & Freebies  Verify & Refresh [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Decile Separation Test [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **410** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
