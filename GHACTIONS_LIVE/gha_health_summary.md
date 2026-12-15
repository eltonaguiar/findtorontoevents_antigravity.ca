# GHA Health Summary (R1-R12)

- **Generated:** 2026-12-15T16:44:59.750030+00:00 · repo `eltonaguiar/findtorontoevents_antigravity.ca`
- **Window:** 2026-12-07T16:44:59.750030+00:00 → 2026-12-15T16:44:59.750030+00:00 (1000 runs scanned, truncated=False; 400 workflows)
- **API budget:** 131/300 calls used

## 1. BROKEN NOW (action required)

| Workflow | Branch | Last failure (ended) | Age h | Conclusion | Ever passed? |
|---|---|---|---|---|---|
| [torontoevent.net] Run Backtests & Deploy Dashboards | main | 2026-12-15T16:43:01Z | 0.03 | failure | yes |
| Workflow lint (actionlint) | main | 2026-12-15T16:42:33Z | 0.04 | failure | yes |
| Deploy FC API Hotfix (3 domains) | main | 2026-12-15T16:41:28Z | 0.06 | failure | NEVER (prune candidate if dormant) |
| Workflow lint (actionlint) | fix/2318-sec-edgar-fail-on-zero | 2026-12-15T16:39:32Z | 0.09 | failure | NEVER (prune candidate if dormant) |
| Live Trading Bot | main | 2026-12-15T16:38:09Z | 0.11 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2300-add-key-to-archive | 2026-12-15T16:11:15Z | 0.56 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2304 | 2026-12-15T16:04:10Z | 0.68 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2302 | 2026-12-15T16:03:01Z | 0.7 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2313 | 2026-12-15T16:02:52Z | 0.7 | failure | NEVER (prune candidate if dormant) |
| CI Tests | fix/2315 | 2026-12-15T16:01:55Z | 0.72 | failure | NEVER (prune candidate if dormant) |

_(+8 more in JSON)_

## 2. FLAPPING (watch list + failing steps)

_None — no workflow has ≥5 fails in its last 15 runs with a green latest._

**R2 monitor-next-run (39 watching):** auto-watch next 2 occurrences; green ⇒ reclassify FLAPPING, missing ⇒ escalate (scheduler dead).
- H-103 Forward Logger @ fix/forward-trackers-20261209 — cadence 720.0h, expect resolution by 2027-02-07T13:47:26.583608+00:00
- 📺 News Video Health Check @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- Penny Skyrocket Detector @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 🧠 Smart Money Intelligence @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00
- 2hour-challenge @ fix/forward-trackers-20261209 — cadence 168.0h, expect resolution by 2026-12-23T13:47:26.583608+00:00

- resolved: CI Tests → **resolved_flapping**
- resolved: CI Tests → **resolved_flapping**
- resolved: Self-Optimizing Trading Bot - Auto-Validates & Tweaks → **resolved_flapping**
- resolved: Live Trading Bot - Canada Edition → **resolved_flapping**
- resolved: Market Beating System - Crypto & Forex Priority → **resolved_flapping**

## 3. QUEUE HOGS (phantom batches, runner hogs, churn %, volume/fan-in)

- **Phantom queued runs (> 24h, 0 jobs):** 4
  - run 47899532422 CI queued 2026-12-07T19:12:20Z (age 189.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899532172 Verification Tests queued 2026-12-07T19:12:20Z (age 189.54h) — uncancelable ⇒ GitHub Support batch
  - run 47899650191 Swarm State Sync queued 2026-12-07T19:13:26Z (age 189.53h) — uncancelable ⇒ GitHub Support batch
  - run 47900249436 Multi-Asset Copytrader Scanner v2  Forex/Futures/Stocks/Commodities queued 2026-12-07T19:22:24Z (age 189.38h) — uncancelable ⇒ GitHub Support batch
- **Runner hogs (in_progress > 2h or > 2x p90):** 6
  - CI Tests — 0.21h running (p90 0.1h)
  - strategy-hub-db-publish — 0.17h running (p90 0.03h)
  - Low-Score Winner Tracker — 0.14h running (p90 0.04h)
  - Smart Picks Tracker — 0.14h running (p90 0.03h)
  - Meta-Strategy Permutation Engine — 0.14h running (p90 0.06h)
- **Cancel churn (≥50% cancelled/15, own tick spacing, timeout-shaped excluded):** 0
- **Timeout kills (R5/R6 `timeout-kill`, excluded from churn):** 1
  - Backfill Missing Audit Trail Sources — run 49566000751 killed at 1811.0s mid-step `Run backfill for missing sources` — timeout problem, not churn
- **CANCEL BUCKETS (R7)** — 78 cancelled run(s) examined (30 jobs probes; created_at herds are cron stamps, not cancel evidence):
  - timeout-shaped: 1 · eviction-shaped: 5 · stack-kill: 53 · pr-close: 0 · external: 19
  - stack-kill sub-buckets: supersede: 0 · cancel-in-progress: 53 (supersede = 'higher priority waiting request' + newer same/referenced run ≤10m)
  - external residual (19) — the true R7 signal, investigate:
    - run 49580799869 Workflow lint (actionlint) — cancelled at 2026-12-15T15:49:05Z (branch fix/2309-non-crypto-ab-test)
    - run 49580799960 Conflict Marker Check — cancelled at 2026-12-15T15:49:06Z (branch fix/2309-non-crypto-ab-test)
    - run 49585831001 panel-filename-guard — cancelled at 2026-12-15T16:11:20Z (branch main)
    - run 49587980054 F821 undefined names — cancelled at 2026-12-15T16:21:00Z (branch main)
    - run 49587979938 Fix Survival — cancelled at 2026-12-15T16:21:00Z (branch main)
    - run 49587979918 Literal Secret Ratchet — cancelled at 2026-12-15T16:21:01Z (branch main)
    - run 49587979912 panel-filename-guard — cancelled at 2026-12-15T16:21:02Z (branch main)
    - run 49588006855 Schedule Guard Gate — cancelled at 2026-12-15T16:21:49Z (branch main)
    - run 49586186487 DNA Genome Daily Pipeline — cancelled at 2026-12-15T16:22:57Z (branch main)
    - run 49588443597 No stale DB passwords — cancelled at 2026-12-15T16:25:05Z (branch main)
- **workflow_run fan-in chains:** 6
  - Deploy Competition to Live Site ← 8 upstreams ≈ 1.8 runs/day
  - [torontoevent.net] Deploy Competition to Live Site ← 4 upstreams ≈ 0.4 runs/day
  - Deploy Battleground to FTP ← 3 upstreams ≈ 0.2 runs/day
  - Deploy FindCryptoPairs to FTP ← 1 upstreams ≈ 0.6 runs/day
  - Deploy findtorontoevents.ca next/events.json ← 1 upstreams ≈ 0.0 runs/day

## 4. STALE / SKIPPED / PRUNE (trigger-aware verdicts)

- **Perpetual skips (R8):** 1
  - dynamic-alpha-engine — skip ratio None — known always-skipped job: measured 2026-11-16 audit: job if: always false (static config)
- **Stale-by-cadence (R9):** 40 (44 dispatch-only workflows EXEMPT by design)
  - _schedule-fields (reusable) [unknown] — NEVER RUN with live trigger (unknown) — dead trigger or broken filter
  - Deploy Alpha Engine Dashboard [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FavCreators Frontend (/fc/) [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy FriendTracker [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca next/events.json [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca core site [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy findtorontoevents.ca integrations page [daily] — SKIPPED(budget): latest-run probe cap reached
  - Deploy penny picks backend [daily] — SKIPPED(budget): latest-run probe cap reached
- **Branch-only push waste (R10):** 0
- **Prune rows (R1: never passed + dormant):** 1
  - CI Tests @ fix/2336-value-screener-artifact — never passed in window, last failure 9999.0h ago

## 5. NOT AN ISSUE (recovered) — suppressed count

**9** workflow/branch group(s) had a success complete AFTER their most recent failure — suppressed per triage principle (recovered failures are explicitly filtered so 'green' and 'filtered noise' stay distinguishable).
- additionally **402** group(s) were plain green (no failure in window).
- queue-hog / stale rows above are live issues, NOT included in this suppressed count.

---

**Rule status:** R1=ok · R2=ok · R3=ok · R4=ok · R5=ok · R6=ok · R7=ok · R8=ok · R9=ok · R10=ok · R11=ok · R12=ok

_Spec: 06_GHA_BEST_PRACTICES_APPROACH.md §2 (R1-R12). Output format: AGENT_PROMPT_job_analysis.md §5. R12 is a static known-findings config block. This report is detection-only: it never retries, kills or cancels anything._
