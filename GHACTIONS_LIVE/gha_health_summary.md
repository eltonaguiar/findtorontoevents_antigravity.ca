# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-05T20:39:29.299301+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-27T20:39:29.299301+00:00 → 2026-12-05T20:39:29.299301+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Portfolio Trackers (Real Money + Theory) | main | 2026-12-05T20:35:40Z | 0.06 | failure | yes |
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-05T20:30:19Z | 0.15 | failure | yes |
| QA Market Validation | main | 2026-12-05T20:24:53Z | 0.24 | failure | yes |
| gha-summary-report | main | 2026-12-05T20:04:34Z | 0.58 | failure | NEVER (prune candidate if dormant) |
| Copy Trader Intelligence  Scrape + Analyze + Track | fix/ct-index-only-push | 2026-12-05T19:45:02Z | 0.91 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (36 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- CI Tests @ chore/theory-lab-paper-desk — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ chore/strategy-hub-v1 — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ poc/live-picks-asset-scan — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- Validation Gates (P0.0h) @ investigate-litellm-port-conflict — cadence 24.0h, expect resolution by 2026-12-05T21:44:47.753162+00:00
- CI Tests @ fix/gha-commit-contention-and-silent-failures — cadence 24.0h, expect resolution by 2026-12-06T05:39:37.511403+00:00

- resolved: .github/workflows/strategy-exploration.yml → **resolved_flapping**
- resolved: QA Market Validation → **resolved_flapping**
- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 0
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Claude's Test - Portfolio Manager — run 47561870293 killed at 317.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 31 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 7 · stack-kill: 11 · pr-close: 0 · external: 12
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 11 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (12) — the true R7 signal, investigate:
    - run 47546324689 Deploy Rise of the Claw Dashboard — cancelled at 2026-12-05T17:53:41Z (branch main)
    - run 47560282953 No stale DB passwords — cancelled at 2026-12-05T19:34:03Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560283112 Conflict Marker Check — cancelled at 2026-12-05T19:34:03Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560282984 Tribunal Runtime Gate — cancelled at 2026-12-05T19:34:03Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560282921 Verification Tests — cancelled at 2026-12-05T19:34:03Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560283099 DB Password Leak Guard — cancelled at 2026-12-05T19:34:06Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560282870 panel-filename-guard — cancelled at 2026-12-05T19:34:09Z (branch hermes-copilot-pagefixes-20261205)
    - run 47559728818 CI Tests — cancelled at 2026-12-05T19:34:20Z (branch hermes-copilot-pagefixes-20261205)
    - run 47560850131 CI Tests — cancelled at 2026-12-05T19:46:52Z (branch hermes-p1-metrics-20261205)
    - run 47561832011 Verification Tests — cancelled at 2026-12-05T19:50:35Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.2 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - DNA Mutation Cycle [daily] — SKIPPED(budget): latest-run probe cap reached
  - DXY State Update [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge decay monitor [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**3** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **317** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
