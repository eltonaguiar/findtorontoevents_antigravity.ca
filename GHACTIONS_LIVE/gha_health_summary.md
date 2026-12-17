# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-17T16:40:05.277708+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-09T16:40:05.277708+00:00 → 2026-12-17T16:40:05.277708+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| GHA Skipped-Run Gate | main | 2026-12-17T16:27:53Z | 0.2 | failure | yes |
| GHCOPILOT prospective paper monitor | main | 2026-12-17T16:26:14Z | 0.23 | failure | yes |
| Daily Feed Summary | main | 2026-12-17T16:07:53Z | 0.54 | failure | yes |
| ML Battleground System F (Claws of Doom) | main | 2026-12-17T15:37:33Z | 1.04 | failure | yes |
| Outcome Resolver  Validate Unresolved Picks | main | 2026-12-17T14:50:45Z | 1.82 | failure | yes |
| Winner Pattern Precursor Scanner | main | 2026-12-17T14:50:21Z | 1.83 | failure | yes |
| Backfill Missing Audit Trail Sources | main | 2026-12-17T14:10:35Z | 2.49 | failure | NEVER (prune candidate if dormant) |
| Strategy Exploration (Scheduled) | main | 2026-12-17T13:46:21Z | 2.9 | failure | NEVER (prune candidate if dormant) |
| forward observations ingest | main | 2026-12-17T13:28:06Z | 3.2 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | futures-roll-2y-scope-addendum | 2026-12-17T13:14:37Z | 3.42 | failure | NEVER (prune candidate if dormant) |

_(+4 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (34 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/2300-add-key-to-archive — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2304 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2302 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2313 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00
- CI Tests @ fix/2315 — cadence 24.0h, expect resolution by 2026-12-17T17:44:59.750030+00:00

- resolved: 2hour-challenge → **resolved_flapping**
- resolved: Auto-Shutdown Source Monitor → **escalated_scheduler_dead**
- resolved: CI Tests → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 237.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 237.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 237.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 237.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Copy Trader Intelligence  Scrape + Analyze + Track — 1.72h running (p90 0.4h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 93 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 11 · stack-kill: 0 · pr-close: 0 · external: 82
  - external residual (82) — the true R7 signal, investigate:
    - run 50041735891 Conflict Marker Check — cancelled at 2026-12-17T11:25:15Z (branch main)
    - run 50064206295 Sports CLV Closing Capture — cancelled at 2026-12-17T13:39:00Z (branch main)
    - run 50066022631 Sports CLV Closing Capture — cancelled at 2026-12-17T13:48:46Z (branch main)
    - run 50067915783 Sports CLV Closing Capture — cancelled at 2026-12-17T13:58:10Z (branch main)
    - run 50061402332 KIMI Goldmine Data Collection — cancelled at 2026-12-17T14:06:30Z (branch main)
    - run 50069728021 Sports CLV Closing Capture — cancelled at 2026-12-17T14:12:17Z (branch main)
    - run 50072590873 Sports CLV Closing Capture — cancelled at 2026-12-17T14:27:01Z (branch main)
    - run 50075689980 Deploy Competition to Live Site — cancelled at 2026-12-17T14:31:58Z (branch main)
    - run 50075636179 Sports CLV Closing Capture — cancelled at 2026-12-17T14:37:24Z (branch main)
    - run 50076682447 Deploy Competition to Live Site — cancelled at 2026-12-17T14:38:14Z (branch main)
    - _(+62 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 2.9 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.4 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **210** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
