# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-10T12:50:15.076732+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-02T12:50:15.076732+00:00 → 2026-12-10T12:50:15.076732+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| QA Market Validation | main | 2026-12-10T12:45:43Z | 0.08 | failure | yes |
| Rapid Validation Engine | main | 2026-12-10T12:37:27Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Secret Scan (M-043) | test/gitleaks-cache-key-proof | 2026-12-10T11:21:29Z | 1.48 | failure | NEVER (prune candidate if dormant) |
| Secret Scan (M-043) | fix/gitleaks-cache-key-allowlist | 2026-12-10T11:01:01Z | 1.82 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (98 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Strategy Genome Evolution @ fix/gha-commit-contention-and-silent-failures — cadence 168.0h, expect resolution by 2026-12-18T09:40:26.649975+00:00
- HC Evaluator Parity Test @ main — cadence 168.0h, expect resolution by 2026-12-21T17:40:07.760734+00:00
- CI Tests @ fix/f821-whole-tree-gate — cadence 24.0h, expect resolution by 2026-12-10T13:43:00.643853+00:00
- CI Tests @ fix/workflow-lint-self-report — cadence 24.0h, expect resolution by 2026-12-10T13:43:00.643853+00:00
- CI Tests @ fix/gha-scheduled-failures-20261208 — cadence 24.0h, expect resolution by 2026-12-10T17:39:41.735314+00:00

- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: CI Tests → **escalated_scheduler_dead**
- resolved: Protected Path Guard → **escalated_scheduler_dead**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 65.63h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 65.63h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 65.61h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 65.46h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 2
  - Picks-Now Live PnL (hourly) — run 48535582673 killed at 917.0s mid-step `Refresh live PnL (mark-to-market)` — timeout problem, not churn
  - guard-bare-git-add — run 48548346244 killed at 304.0s mid-step `?` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 43 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 2 · eviction-shaped: 0 · stack-kill: 9 · pr-close: 0 · external: 32
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 9 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (32) — the true R7 signal, investigate:
    - run 48529663176 CI Tests — cancelled at 2026-12-10T11:03:43Z (branch fix/cache-walk-forward-pip-20261210)
    - run 48530985928 CI Tests — cancelled at 2026-12-10T11:06:39Z (branch test/gitleaks-cache-key-proof)
    - run 48531948920 CI Tests — cancelled at 2026-12-10T11:09:42Z (branch test/gitleaks-cache-key-proof)
    - run 48532492547 CI Tests — cancelled at 2026-12-10T11:14:35Z (branch test/gitleaks-cache-key-proof)
    - run 48533782687 DB Password Leak Guard — cancelled at 2026-12-10T11:17:08Z (branch test/gitleaks-cache-key-proof)
    - run 48533782820 masking-policy-lint — cancelled at 2026-12-10T11:17:08Z (branch test/gitleaks-cache-key-proof)
    - run 48533782771 Workflow PYTHONPATH Guard — cancelled at 2026-12-10T11:17:09Z (branch test/gitleaks-cache-key-proof)
    - run 48533782586 Secret Scan (M-043) — cancelled at 2026-12-10T11:17:09Z (branch test/gitleaks-cache-key-proof)
    - run 48533337699 CI Tests — cancelled at 2026-12-10T11:17:10Z (branch test/gitleaks-cache-key-proof)
    - run 48533823101 CI Tests — cancelled at 2026-12-10T11:20:06Z (branch test/gitleaks-cache-key-proof)
    - _(+12 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.5 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.2 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.4 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - dispatch fte-registry-changed [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - EQ forward tracker (EQ-04/EQ-05) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**5** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **422** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
