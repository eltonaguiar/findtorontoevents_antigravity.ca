# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-15T20:42:19.188000+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-07T20:42:19.188000+00:00 → 2026-12-15T20:42:19.188000+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| [torontoevent.net] Spike Scanner | main | 2026-12-15T20:36:51Z | 0.09 | failure | yes |
| DNA Strategy Pipeline | main | 2026-12-15T20:36:19Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-15T20:32:25Z | 0.17 | failure | yes |
| [torontoevent.net] Rapid Validation Engine | main | 2026-12-15T20:28:44Z | 0.23 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2330-deploy-unknown-flag-guard | 2026-12-15T19:58:48Z | 0.73 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2330-unknown-flag-guard-only | 2026-12-15T19:58:07Z | 0.74 | failure | NEVER (prune candidate if dormant) |
| ML Forward Test 1745 Models | main | 2026-12-15T17:54:20Z | 2.8 | failure | NEVER (prune candidate if dormant) |
| MOMENTUM SCALP SCANNER - Dynamic Universe Expansion | main | 2026-12-15T17:28:49Z | 3.23 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/cred-sweep-fail-loud-auth | 2026-12-15T17:01:27Z | 3.68 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2329-disable-stale-review | 2026-12-15T16:55:29Z | 3.78 | failure | NEVER (prune candidate if dormant) |

_(+4 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (41 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 🧠 Smart Money Intelligence @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 2hour-challenge @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: Check Streamer Live Status → **resolved_flapping**
- resolved: Goldmine Tracker - Archive & Maintain → **resolved_flapping**
- resolved: Live Trading Bot → **resolved_flapping**
- resolved: Historical Survivor Backtest → **resolved_flapping**
- resolved: Clean Ledger v2 Rebuild → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 193.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 193.5h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 193.48h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 193.33h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Meta-Strategy Permutation Engine — run 49609116281 killed at 1817.0s mid-step `Run evolutionary genome optimization` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 56 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 3 · stack-kill: 38 · pr-close: 0 · external: 14
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 38 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (14) — the true R7 signal, investigate:
    - run 49591977302 panel-filename-guard — cancelled at 2026-12-15T16:39:47Z (branch main)
    - run 49593942636 Conflict Marker Check — cancelled at 2026-12-15T16:50:17Z (branch main)
    - run 49593907208 F821 undefined names — cancelled at 2026-12-15T16:50:17Z (branch main)
    - run 49593907284 Schedule Guard Gate — cancelled at 2026-12-15T16:50:17Z (branch main)
    - run 49593907182 Fix Survival — cancelled at 2026-12-15T16:50:17Z (branch main)
    - run 49593907264 Literal Secret Ratchet — cancelled at 2026-12-15T16:50:18Z (branch main)
    - run 49593907439 Workflow lint (actionlint) — cancelled at 2026-12-15T16:50:18Z (branch main)
    - run 49593907188 guard-bare-git-add — cancelled at 2026-12-15T16:50:18Z (branch main)
    - run 49593907210 Workflow PYTHONPATH Guard — cancelled at 2026-12-15T16:50:21Z (branch main)
    - run 49594450246 No stale DB passwords — cancelled at 2026-12-15T16:52:15Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**10** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **290** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
