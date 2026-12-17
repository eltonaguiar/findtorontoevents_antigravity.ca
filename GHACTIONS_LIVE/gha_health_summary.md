# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-17T12:39:51.059486+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-09T12:39:51.059486+00:00 → 2026-12-17T12:39:51.059486+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 81/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| GHCOPILOT prospective paper monitor | main | 2026-12-17T12:33:20Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-17T12:30:14Z | 0.16 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/db-sync-import-credential-failfast | 2026-12-17T12:03:28Z | 0.61 | failure | NEVER (prune candidate if dormant) |
| 🧠 Smart Money Intelligence | fix/db-sync-import-credential-failfast | 2026-12-17T12:02:48Z | 0.62 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/q4-workflows | 2026-12-17T11:52:11Z | 0.79 | failure | NEVER (prune candidate if dormant) |
| 🧠 Smart Money Intelligence | fix/q4-workflows | 2026-12-17T11:51:18Z | 0.81 | failure | NEVER (prune candidate if dormant) |
| Backfill Missing Audit Trail Sources | main | 2026-12-17T11:27:18Z | 1.21 | failure | NEVER (prune candidate if dormant) |
| Auto-Shutdown Source Monitor | main | 2026-12-17T08:54:19Z | 3.76 | failure | NEVER (prune candidate if dormant) |
| forward observations ingest | main | 2026-12-17T07:25:31Z | 5.24 | failure | NEVER (prune candidate if dormant) |
| Quant Auditor (deep nightly) | main | 2026-12-17T07:25:35Z | 5.24 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (32 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 2hour-challenge @ main — cadence 168.0h, expect resolution by 2026-12-29T13:48:55.403742+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-17T13:48:55.403742+00:00
- CI Tests @ fix/2300-add-key-to-archive — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2304 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2302 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00

- resolved: Claude Code Gainer ML Tracker → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 233.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 233.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 233.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 233.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 5 cancelled run(s) examined (5 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 1 · stack-kill: 1 · pr-close: 0 · external: 3
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 1 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (3) — the true R7 signal, investigate:
    - run 49997489732 DB Sync: findtorontoevents.ca  torontoevent.net — cancelled at 2026-12-17T08:19:46Z (branch main)
    - run 50012890979 DB Sync: Bi-directional User Data — cancelled at 2026-12-17T09:18:16Z (branch main)
    - run 50041735891 Conflict Marker Check — cancelled at 2026-12-17T11:25:15Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Survival [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - Full-site JS errors (live) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **212** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
