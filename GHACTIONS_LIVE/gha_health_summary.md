# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-27T12:39:58.994638+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-19T12:39:58.994638+00:00 → 2026-12-27T12:39:58.994638+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 107/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Auto-Shutdown Source Monitor | main | 2026-12-27T08:54:16Z | 3.76 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (6 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-004 — Inventory Surprise + Roll Yield Backtest (real EIA data) @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Mutation analysis report @ fix/worktree-rm-guard — cadence 168.0h, expect resolution by 2027-01-08T01:48:38.496086+00:00
- Auto-Shutdown Source Monitor @ main — cadence 24.0h, expect resolution by 2026-12-27T13:39:49.694164+00:00
- Overnight Mutations @ main — cadence 168.0h, expect resolution by 2027-01-09T05:39:51.563254+00:00
- Strategy Exploration (Scheduled) @ main — cadence 24.0h, expect resolution by 2026-12-28T05:39:51.563254+00:00

- resolved: Secret rotation check (declared expiry) → **escalated_scheduler_dead**
- resolved: Deploy findtorontoevents.ca core site → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 473.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 473.46h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 473.44h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 473.29h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities — run 52080409741 killed at 910.0s mid-step `Checkout` — timeout problem, not churn
  - crypto intraday sim — run 52096406846 killed at 1515.0s mid-step `Bridge pilot closes into the forward ledger` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 18 cancelled run(s) examined (18 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 0 · stack-kill: 8 · pr-close: 0 · external: 8
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 8 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (8) — the true R7 signal, investigate:
    - run 52087121572 Workflow PYTHONPATH Guard — cancelled at 2026-12-27T09:19:45Z (branch fix/mirror-site-empty-creds-and-verify)
    - run 52087121580 masking-policy-lint — cancelled at 2026-12-27T09:19:46Z (branch fix/mirror-site-empty-creds-and-verify)
    - run 52087121598 DB Password Leak Guard — cancelled at 2026-12-27T09:19:47Z (branch fix/mirror-site-empty-creds-and-verify)
    - run 52089774541 Conflict Marker Check — cancelled at 2026-12-27T09:43:07Z (branch main)
    - run 52095593135 Conflict Marker Check — cancelled at 2026-12-27T10:33:56Z (branch fix/dup-guard-primary-ratelimit)
    - run 52108384059 masking-policy-lint — cancelled at 2026-12-27T12:27:14Z (branch fix/mirror-verify-gate-ack)
    - run 52108384198 DB Password Leak Guard — cancelled at 2026-12-27T12:27:15Z (branch fix/mirror-verify-gate-ack)
    - run 52108384195 Workflow PYTHONPATH Guard — cancelled at 2026-12-27T12:27:16Z (branch fix/mirror-verify-gate-ack)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.1 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (49 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **278** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
