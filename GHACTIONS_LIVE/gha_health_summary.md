# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-19T12:39:24.598986+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-11T12:39:24.598986+00:00 → 2026-12-19T12:39:24.598986+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 129/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Clean Ledger v2 Rebuild | main | 2026-12-19T12:36:46Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| GHCOPILOT prospective paper monitor | main | 2026-12-19T12:27:51Z | 0.19 | failure | NEVER (prune candidate if dormant) |
| Backfill Missing Audit Trail Sources | main | 2026-12-19T11:52:34Z | 0.78 | failure | NEVER (prune candidate if dormant) |
| Live Picks Tracker | main | 2026-12-19T11:42:24Z | 0.95 | failure | NEVER (prune candidate if dormant) |
| Quick Guess ML Agent | main | 2026-12-19T11:42:39Z | 0.95 | failure | NEVER (prune candidate if dormant) |
| ML Battleground System F (Claws of Doom) | main | 2026-12-19T11:31:47Z | 1.13 | failure | NEVER (prune candidate if dormant) |
| DB Sync: findtorontoevents.ca  torontoevent.net | main | 2026-12-19T11:29:52Z | 1.16 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/picks-payload-timestamps | 2026-12-19T10:45:12Z | 1.9 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/hub-staleness-labels | 2026-12-19T10:40:46Z | 1.98 | failure | NEVER (prune candidate if dormant) |
| Hub Data Sync | main | 2026-12-19T10:23:22Z | 2.27 | failure | NEVER (prune candidate if dormant) |

_(+1 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (26 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- 🧠 Smart Money Intelligence @ fix/db-sync-import-credential-failfast — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- 🧠 Smart Money Intelligence @ fix/q4-workflows — cadence 168.0h, expect resolution by 2026-12-31T13:39:51.059486+00:00
- Strategy Exploration (Scheduled) @ main — cadence 24.0h, expect resolution by 2026-12-19T17:40:05.277708+00:00
- Audit Impact Tracker @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00
- audit3 Health Monitor @ main — cadence 24.0h, expect resolution by 2026-12-19T21:39:18.733785+00:00

- resolved: Backfill Missing Audit Trail Sources → **escalated_still_broken**
- resolved: forward observations ingest → **escalated_scheduler_dead**
- resolved: EQ forward tracker (EQ-04/EQ-05) → **escalated_scheduler_dead**
- resolved: ETF forward tracker (ET-02/03/04/05/07) → **escalated_scheduler_dead**
- resolved: Schema Drift Audit → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - DNA Genome Daily Pipeline — 3.47h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Crypto Signal Engine — run 50477431132 killed at 1824.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 310 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 0 · stack-kill: 7 · pr-close: 0 · external: 302
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 7 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (302) — the true R7 signal, investigate:
    - run 50457013844 Sports CLV Closing Capture — cancelled at 2026-12-19T07:11:25Z (branch main)
    - run 50458381437 Sports CLV Closing Capture — cancelled at 2026-12-19T07:22:10Z (branch main)
    - run 50457116437 Sustained Gainer Confluence Scanner — cancelled at 2026-12-19T07:27:54Z (branch main)
    - run 50457884985 [torontoevent.net] Spike Scanner — cancelled at 2026-12-19T07:33:29Z (branch main)
    - run 50458179125 Polymarket Prediction Market Signals (Multi-Asset) — cancelled at 2026-12-19T07:35:12Z (branch main)
    - run 50458311868 Consensus Outcome Tracker — cancelled at 2026-12-19T07:35:50Z (branch main)
    - run 50459368909 Sports CLV Closing Capture — cancelled at 2026-12-19T07:36:15Z (branch main)
    - run 50458383483 Rapid Fire - NOW Scanner — cancelled at 2026-12-19T07:36:45Z (branch main)
    - run 50458528484 Crypto Signal Engine — cancelled at 2026-12-19T07:40:54Z (branch main)
    - run 50458622725 ALPHA ENGINE Gainer Capture (15min) — cancelled at 2026-12-19T07:42:48Z (branch main)
    - _(+282 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 4.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.9 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.2 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 3
  - Deploy FindCryptoPairs to FTP — skip ratio 0.82 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - [torontoevent.net] Deploy Competition to Live Site — skip ratio 0.83 — perpetual skip: dead code / broken filter (if: always false or paths never match)
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Survival [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**8** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **212** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
