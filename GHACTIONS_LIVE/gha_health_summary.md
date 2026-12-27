# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-27T00:50:05.056902+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-19T00:50:05.056902+00:00 → 2026-12-27T00:50:05.056902+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 93/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Statistical Rigor Validation - Thousands of Signals | main | 2026-12-27T00:45:48Z | 0.07 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (40 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/db-tmp-script-reaper — cadence 24.0h, expect resolution by 2026-12-27T01:48:38.496086+00:00
- prereg-denominator-guard @ fix/worktree-rm-guard — cadence 24.0h, expect resolution by 2026-12-27T01:48:38.496086+00:00
- GHA Workflow Census @ fix/worktree-rm-guard — cadence 24.0h, expect resolution by 2026-12-27T01:48:38.496086+00:00
- Money-Ready Verdict Snapshot @ fix/worktree-rm-guard — cadence 24.0h, expect resolution by 2026-12-27T01:48:38.496086+00:00
- Scrape events @ fix/worktree-rm-guard — cadence 24.0h, expect resolution by 2026-12-27T01:48:38.496086+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Deploy FC API Hotfix (3 domains) → **escalated_scheduler_dead**
- resolved: Deploy FC API Hotfix (3 domains) → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 461.63h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 461.63h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 461.61h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 461.46h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 4
  - AsterDEX Paper Trading — run 52002730229 killed at 743.0s mid-step `Deploy dashboard to FTP` — timeout problem, not churn
  - Deploy Competition to Live Site — run 51996558258 killed at 1830.0s mid-step `Deploy competition files to live site via FTP` — timeout problem, not churn
  - Meme Coin Scanner v2  Fixed & Monitored — run 52018490017 killed at 310.0s mid-step `Checkout code` — timeout problem, not churn
  - Meta-Strategy Permutation Engine — run 52028165661 killed at 1824.0s mid-step `Run evolutionary genome optimization` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 11 cancelled run(s) examined (11 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 4 · eviction-shaped: 4 · stack-kill: 0 · pr-close: 0 · external: 3
  - external residual (3) — the true R7 signal, investigate:
    - run 52000399211 Deploy Competition to Live Site — cancelled at 2026-12-26T20:26:48Z (branch main)
    - run 51996626003 GHCOPILOT prospective paper monitor — cancelled at 2026-12-26T20:44:06Z (branch main)
    - run 51997668493 Cross-System Signal Aggregator — cancelled at 2026-12-26T20:47:25Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**20** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **234** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
