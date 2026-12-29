# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-29T08:39:32.489289+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-21T08:39:32.489289+00:00 → 2026-12-29T08:39:32.489289+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 117/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| FRED Macro Refresh | main | 2026-12-29T08:02:02Z | 0.63 | failure | NEVER (prune candidate if dormant) |
| Secret rotation check (declared expiry) | main | 2026-12-29T07:53:03Z | 0.77 | failure | NEVER (prune candidate if dormant) |
| DB Password Leak Guard | feat/monitor-blocked-verdict | 2026-12-29T06:57:16Z | 1.7 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (11 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Branch Large File Duplicate Guard @ main — cadence 168.0h, expect resolution by 2027-01-10T09:53:03.414837+00:00
- CI Tests @ fix/strategy-exploration-fx-tail — cadence 24.0h, expect resolution by 2026-12-29T17:39:46.022237+00:00

- resolved: Auto-Shutdown Source Monitor → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 517.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 517.45h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 517.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 517.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - CI — run 52473012180 killed at 610.0s mid-step `Run actions/checkout@v7` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 23 cancelled run(s) examined (23 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 3 · stack-kill: 6 · pr-close: 0 · external: 13
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 6 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (13) — the true R7 signal, investigate:
    - run 52463237400 Conflict Marker Check — cancelled at 2026-12-29T06:18:41Z (branch main)
    - run 52464060549 AsterDEX Paper Trading — cancelled at 2026-12-29T06:36:42Z (branch main)
    - run 52470615019 panel-filename-guard — cancelled at 2026-12-29T07:12:28Z (branch main)
    - run 52470615215 F821 undefined names — cancelled at 2026-12-29T07:12:29Z (branch main)
    - run 52473012157 Literal Secret Ratchet — cancelled at 2026-12-29T07:28:22Z (branch main)
    - run 52473012256 F821 undefined names — cancelled at 2026-12-29T07:28:22Z (branch main)
    - run 52473012281 Workflow lint (actionlint) — cancelled at 2026-12-29T07:28:24Z (branch main)
    - run 52473012221 Workflow PYTHONPATH Guard — cancelled at 2026-12-29T07:28:24Z (branch main)
    - run 52473012386 Fix Survival — cancelled at 2026-12-29T07:28:24Z (branch main)
    - run 52473012118 No stale DB passwords — cancelled at 2026-12-29T07:28:24Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.0 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Historical Survivor Backtest [daily] — SKIPPED(budget): latest-run probe cap reached
  - Full-site JS errors (live) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Full Suite Timing (non-blocking) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
  - Futures Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - fx-cost-overlap [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**4** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **382** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
