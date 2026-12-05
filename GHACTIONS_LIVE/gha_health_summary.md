# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-05T12:40:03.695978+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-27T12:40:03.695978+00:00 → 2026-12-05T12:40:03.695978+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| .github/workflows/strategy-exploration.yml | main | 2026-12-05T12:33:45Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| CI Tests | main | 2026-12-05T12:32:43Z | 0.12 | failure | yes |
| GHA Workflow Census | main | 2026-12-05T12:28:27Z | 0.19 | failure | NEVER (prune candidate if dormant) |
| gha-quality-framework | main | 2026-12-05T12:28:25Z | 0.19 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | main | 2026-12-05T12:28:21Z | 0.2 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | port/stocksunify2-into-main | 2026-12-05T12:22:26Z | 0.29 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/strategy-exploration.yml | port/findtorontoevents-ca-useful | 2026-12-05T12:21:32Z | 0.31 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/strategy-exploration.yml | port/stocksunify2-into-main | 2026-12-05T12:21:21Z | 0.31 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/strategy-exploration.yml | port/clawsofdoom-useful | 2026-12-05T11:52:44Z | 0.79 | failure | NEVER (prune candidate if dormant) |
| .github/workflows/strategy-exploration.yml | feat/consult-qwen4-provider-20261205 | 2026-12-05T11:27:12Z | 1.21 | failure | NEVER (prune candidate if dormant) |

_(+14 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (37 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- Validation Gates (P0.0h) @ investigate-litellm-port-conflict — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ fix/gha-commit-contention-and-silent-failures — cadence 24.0h, expect resolution by 2026-12-06T05:39:37.511403+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: Backfill Missing Audit Trail Sources → **resolved_flapping**
- resolved: Sidecar Status Markdown Update → **resolved_flapping**
- resolved: Mega Mutation Live Tracker → **resolved_flapping**
- resolved: Copy Trader Forward Test → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 3.59h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 6
  - Dashboard Pick Trader — run 47505550424 killed at 620.0s mid-step `Commit portfolio changes` — timeout problem, not churn
  - ML Battleground System F (Claws of Doom) — run 47504971770 killed at 319.0s mid-step `Commit synced data` — timeout problem, not churn
  - MOMENTUM TRACKER - Real-Time Gainer Scanner — run 47506503204 killed at 618.0s mid-step `Commit results` — timeout problem, not churn
  - Meta-Strategy Permutation Engine — run 47512306049 killed at 1819.0s mid-step `Commit results` — timeout problem, not churn
  - OBI Hourly Snapshot — run 47505660909 killed at 619.0s mid-step `Commit OBI cache` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 39 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 6 · eviction-shaped: 4 · stack-kill: 6 · pr-close: 0 · external: 23
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 6 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (23) — the true R7 signal, investigate:
    - run 47502966906 No stale DB passwords — cancelled at 2026-12-05T09:12:13Z (branch fix/credential-keys-20261205)
    - run 47502966924 Conflict Marker Check — cancelled at 2026-12-05T09:12:16Z (branch fix/credential-keys-20261205)
    - run 47502967010 PHP 5.2 Compatibility Lint — cancelled at 2026-12-05T09:12:17Z (branch fix/credential-keys-20261205)
    - run 47502966907 panel-filename-guard — cancelled at 2026-12-05T09:12:22Z (branch fix/credential-keys-20261205)
    - run 47502966880 Tribunal Runtime Gate — cancelled at 2026-12-05T09:12:27Z (branch fix/credential-keys-20261205)
    - run 47503983590 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T09:25:59Z (branch main)
    - run 47506382115 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T09:58:17Z (branch main)
    - run 47504104473 Smart Picks Tracker — cancelled at 2026-12-05T10:23:55Z (branch main)
    - run 47506520665 Winner Pattern Precursor Scanner — cancelled at 2026-12-05T10:24:08Z (branch main)
    - run 47509055121 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-05T10:24:38Z (branch main)
    - _(+3 more in JSON)_
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.8 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - Workflow lint (actionlint) @ fix/gha-invalid-workflow-and-reports-pin — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**62** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **207** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
