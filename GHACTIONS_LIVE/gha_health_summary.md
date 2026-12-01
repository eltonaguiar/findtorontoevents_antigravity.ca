# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-01T12:52:39.007302+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-11-23T12:52:39.007302+00:00 → 2026-12-01T12:52:39.007302+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 121/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds | main | 2026-12-01T12:50:07Z | 0.04 | failure | NEVER (prune candidate if dormant) |
| DB Freshness Guardian | main | 2026-12-01T12:40:07Z | 0.21 | failure | NEVER (prune candidate if dormant) |
| Validation Gates (P0.0h) | audit/variant-screen-pbo-inversion | 2026-12-01T10:11:01Z | 2.69 | failure | NEVER (prune candidate if dormant) |

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (10 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- Branch Large File Duplicate Guard @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- H-002 PEAD Shadow Collector @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Algorithm Competition Refresh @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- audit3 evidence registry @ verify/self-hosted-routing — cadence 168.0h, expect resolution by 2026-12-10T09:40:45.658749+00:00
- Refresh Movies Databases (50webs + GoDaddy) @ main — cadence 24.0h, expect resolution by 2026-12-01T13:39:57.021691+00:00

- resolved: Sign-Coherence Gate → **escalated_scheduler_dead**
- resolved: Gate Config Emit → **resolved_flapping**
- resolved: forward observations ingest → **resolved_flapping**
- resolved: ALPHA ENGINE FAST Tighter TP/SL, Shorter Holds → **escalated_still_broken**
- resolved: DB Freshness Guardian → **escalated_still_broken**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 0
- **Runner hogs (in_progress > 2h or > 2x p90):** 1
  - Discord Bot  Persistent — 5.37h running (p90 n/a)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 0
- **CANCEL BUCKETS (R7)** — 27 cancelled run(s) examined (27 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 0 · eviction-shaped: 5 · stack-kill: 15 · pr-close: 0 · external: 7
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 15 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (7) — the true R7 signal, investigate:
    - run 46621129798 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-01T09:57:27Z (branch main)
    - run 46621703736 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-01T10:00:40Z (branch main)
    - run 46642661748 Verification Tests — cancelled at 2026-12-01T12:05:32Z (branch audit/etf19-carry-pit)
    - run 46643197031 No stale DB passwords — cancelled at 2026-12-01T12:08:35Z (branch fup-pbo-missing-policy)
    - run 46646360962 [torontoevent.net] Deploy Rise of the Claw — cancelled at 2026-12-01T12:28:41Z (branch main)
    - run 46648830022 CI Tests — cancelled at 2026-12-01T12:46:44Z (branch audit/mf19-distribution-carry)
    - run 46649467634 CI Tests — cancelled at 2026-12-01T12:51:41Z (branch audit/mf19-distribution-carry)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 3.0 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.6 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.6 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 1.1 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (35 dispatch-only workflows EXEMPT by design)
  - Dynamic Runner Template [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Edge stability refresh [daily] — SKIPPED(budget): latest-run probe cap reached
  - Equities & Stocks Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Agent [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF & Bond Scanner [weekly] — SKIPPED(budget): latest-run probe cap reached
  - ETF Trend Forward Clock (month-end) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Feature Stability Check (Weekly) [weekly] — SKIPPED(budget): latest-run probe cap reached
  - Refresh Movies Databases (50webs + GoDaddy) [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 0

## 5. NOT AN ISSUE (recovered) — suppressed count

**2** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **332** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
