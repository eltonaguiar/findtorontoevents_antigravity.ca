# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-02T16:45:52.361556+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-24T16:45:52.361556+00:00 → 2026-12-02T16:45:52.361556+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 127/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| Copy Trader Intelligence  Scrape + Analyze + Track | main | 2026-12-02T16:26:33Z | 0.32 | failure | yes |
| QA Market Validation | main | 2026-12-02T16:03:38Z | 0.7 | failure | yes |
| CI Tests | fix/gha-retry-5xx-and-autostash | 2026-12-02T12:11:34Z | 4.57 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (15 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Branch Large File Duplicate Guard @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- H-002 PEAD Shadow Collector @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Algorithm Competition Refresh @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- audit3 evidence registry @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- CI Tests @ ingest-50webs-read — cadence 24.0h, expect resolution by 2026-12-03T09:49:34.278928+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: Copy Trader Intelligence  Scrape + Analyze + Track → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 4.11h running (p90 0.21h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 3
  - Claude's Test - Portfolio Manager — run 46883005219 killed at 321.0s mid-step `Commit updated state and dashboard` — timeout problem, not churn
  - Kalshi snapshot (sports markets cache) — run 46883569426 killed at 1221.0s mid-step `?` — timeout problem, not churn
  - Meta-Strategy Permutation Engine — run 46883010263 killed at 1818.0s mid-step `Commit results` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 51 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 3 · eviction-shaped: 7 · stack-kill: 22 · pr-close: 0 · external: 19
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 22 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (19) — the true R7 signal, investigate:
    - run 46876500527 DB Password Leak Guard — cancelled at 2026-12-02T11:59:13Z (branch fix/gha-silent-failures-20261202)
    - run 46876500437 masking-policy-lint — cancelled at 2026-12-02T11:59:13Z (branch fix/gha-silent-failures-20261202)
    - run 46878229288 Verification Tests — cancelled at 2026-12-02T12:09:57Z (branch main)
    - run 46878208178 provenance-verify — cancelled at 2026-12-02T12:24:06Z (branch main)
    - run 46881308542 CI Tests — cancelled at 2026-12-02T12:32:07Z (branch gha-fix-clean)
    - run 46883009139 No stale DB passwords — cancelled at 2026-12-02T12:38:00Z (branch main)
    - run 46881172270 Discord Bot  Persistent — cancelled at 2026-12-02T12:39:18Z (branch main)
    - run 46886638369 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-02T13:02:13Z (branch main)
    - run 46883785226 ALPHA ENGINE - Live Autonomous Scanner — cancelled at 2026-12-02T14:35:42Z (branch main)
    - run 46919112399 Conflict Marker Check — cancelled at 2026-12-02T15:48:36Z (branch buffy/rescue-tmp-gha-20261202)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.5 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.8 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (40 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Feature Signals — Non-LLM Emitters [daily] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Fix Battleground Deployment [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Benchmark Ledger Refresh (Daily) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Forward Ledger — daily sync [daily] — SKIPPED(budget): latest-run probe cap reached
  - Funding-Rate Archive Collector [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**7** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **286** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
