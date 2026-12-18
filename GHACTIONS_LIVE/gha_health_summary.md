# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-18T16:40:08.594405+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-10T16:40:08.594405+00:00 → 2026-12-18T16:40:08.594405+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 128/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Backfill Missing Audit Trail Sources | main | 2026-12-18T16:34:09Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| Deploy Competition to Live Site | main | 2026-12-18T16:34:24Z | 0.1 | failure | yes |
| Claude Code Gainer ML Tracker | main | 2026-12-18T16:34:08Z | 0.1 | failure | NEVER (prune candidate if dormant) |
| GHCOPILOT prospective paper monitor | main | 2026-12-18T16:28:10Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| GHA Skipped-Run Gate | main | 2026-12-18T16:27:13Z | 0.22 | failure | yes |
| DB Freshness Guardian | main | 2026-12-18T16:23:28Z | 0.28 | failure | yes |
| Coinglass DNA Scanner | main | 2026-12-18T16:19:26Z | 0.35 | failure | yes |
| Clean Ledger v2 Rebuild | main | 2026-12-18T16:15:41Z | 0.41 | failure | NEVER (prune candidate if dormant) |
| Meta-Strategy Permutation Engine | main | 2026-12-18T15:42:49Z | 0.96 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-18T15:38:26Z | 1.03 | failure | NEVER (prune candidate if dormant) |

_(+4 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (30 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ fix/canonical-labels-penny-meme — cadence 24.0h, expect resolution by 2026-12-18T17:39:43.470583+00:00
- CI Tests @ fix/2396-crypto-basis-gate-qa-tests — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- CI Tests @ fix/2396-crypto-basis-fullwindow-qa — cadence 24.0h, expect resolution by 2026-12-18T21:39:45.371712+00:00
- Backfill Missing Audit Trail Sources @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00
- forward observations ingest @ main — cadence 24.0h, expect resolution by 2026-12-19T09:39:47.220256+00:00

- resolved: Audit Impact Tracker → **resolved_flapping**
- resolved: LIVE SPIKE TRADING - Autonomous Crypto Monitor → **resolved_flapping**
- resolved: GHCOPILOT prospective paper monitor → **escalated_still_broken**
- resolved: Live Picks Tracker → **resolved_flapping**
- resolved: Meta-Strategy Permutation Engine → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 2
  - Copy Trader Intelligence  Scrape + Analyze + Track — 3.72h running (p90 5.38h)
  - LIVE SPIKE TRADING - Autonomous Crypto Monitor — 2.45h running (p90 1.9h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 335 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 29 · stack-kill: 11 · pr-close: 0 · external: 295
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 11 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (295) — the true R7 signal, investigate:
    - run 50279201175 Sports CLV Closing Capture — cancelled at 2026-12-18T10:56:15Z (branch main)
    - run 50280679679 Sports CLV Closing Capture — cancelled at 2026-12-18T11:10:46Z (branch main)
    - run 50278171853 Crypto Signal Engine — cancelled at 2026-12-18T11:12:45Z (branch main)
    - run 50278681490 MOMENTUM CATCHER - Real-time Pump Detector — cancelled at 2026-12-18T11:14:06Z (branch main)
    - run 50279165533 QUAN ENGINE - Live Autonomous Scanner — cancelled at 2026-12-18T11:16:35Z (branch main)
    - run 50279819792 Claude's Test - Portfolio Manager — cancelled at 2026-12-18T11:21:24Z (branch main)
    - run 50283044552 Sports CLV Closing Capture — cancelled at 2026-12-18T11:21:38Z (branch main)
    - run 50279788699 GHA log archive (quota-friendly) — cancelled at 2026-12-18T11:21:38Z (branch main)
    - run 50279919581 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-18T11:22:59Z (branch main)
    - run 50280170727 Winner Pattern Precursor Scanner — cancelled at 2026-12-18T11:23:47Z (branch main)
    - _(+275 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 2
  - Deploy FindCryptoPairs to FTP — skip ratio 0.85 — perpetual skip: dead code / broken filter (if: always false or paths never match)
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

**11** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **188** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
