# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-14T04:47:57.570724+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-06T04:47:57.570724+00:00 → 2026-12-14T04:47:57.570724+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 87/300 calls used

## 1. BROKEN NOW (action required)

_None — no workflow is failed with no subsequent success in window._

## 2. FLAPPING (watch list + failing steps)

| Workflow | Branch | Fails/15 | Failing steps | Infra vs bug |
|---|---|---|---|---|
| Sports CLV Closing Capture | main | 5/15 | Self-test (offline) | infra 0 / bug 2 |

**R2 monitor-next-run (20 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- 🧠 Smart Money Intelligence @ fix/gha-scheduled-failures-20261208 — cadence 168.0h, expect resolution by 2026-12-22T17:39:41.735314+00:00
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: Hierarchical Bayesian Edge Update → **resolved_flapping**
- resolved: Sports CLV Closing Capture → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 153.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 153.59h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 153.58h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 153.43h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 7 cancelled run(s) examined (7 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 0 · stack-kill: 0 · pr-close: 0 · external: 7
  - external residual (7) — the true R7 signal, investigate:
    - run 49180567827 Sports CLV Closing Capture — cancelled at 2026-12-13T23:54:10Z (branch main)
    - run 49194488381 Conflict Marker Check — cancelled at 2026-12-14T01:51:52Z (branch main)
    - run 49196712067 Conflict Marker Check — cancelled at 2026-12-14T02:12:07Z (branch main)
    - run 49196712055 Fix Survival — cancelled at 2026-12-14T02:12:09Z (branch main)
    - run 49196712001 Workflow lint (actionlint) — cancelled at 2026-12-14T02:12:10Z (branch main)
    - run 49196712023 Workflow PYTHONPATH Guard — cancelled at 2026-12-14T02:12:12Z (branch main)
    - run 49196712003 Literal Secret Ratchet — cancelled at 2026-12-14T02:12:13Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.6 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.1 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (45 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF forward tracker (ET-02/03/04/05/07) [daily] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**6** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **260** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
