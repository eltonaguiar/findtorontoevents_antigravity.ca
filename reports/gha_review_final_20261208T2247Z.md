# GHA review — final state, 2026-12-08 (22:47Z snapshot)

Provenance: fresh tracker snapshot pulled from gx10 with `sqlite3 .backup` at **22:47Z**
(collector `last_run` 22:21:20Z, `live_main_snapshot_at` 22:29:54Z, 1,126 API calls for the cycle).
Two views are reported because the tracker has two: `runs` is branch-blind, `live_main_latest` is main-only.

## 1. Counts

| view | success | failure | cancelled | skipped | in_progress | queued/pending | no-run |
|---|---|---|---|---|---|---|---|
| repo-wide (`runs`, newest conclusion per workflow) | 389 | 6 | 3 | 1 | 16 | 17 | — |
| **main only** (`live_main_latest`, 434 rows) | **391** | **5** | **2** | 1 | 14 | 1 pending | **20** |

Delta vs the 20:50Z snapshot (395 success / 16 failure / 5 cancelled / 1 skipped / 21 no-run): **failure 16 → 6**,
cancelled 5 → 3, success 395 → 389 on a denominator that grew 429 → 432 as new workflow files were added.

## 2. The five main-branch failures, with their true state

| workflow | last main run | what the log says | status |
|---|---|---|---|
| `ci-tests.yml` | 22:10:47Z | the two #1643 tests | **fixed at 22:37Z** by `cdf360b0` (#1665); run predates the fix |
| `workflow-lint.yml` | 22:14:58Z | stale `queue` exemption + `checkout@v6` pins | **fixed**: #1677 merged 22:23Z (`18ab3676`) |
| `eq-forward-tracker.yml` | 05:48:36Z | EQ-04 optimiser gap-fill | **fixed at 22:03Z** by #1635 (`ea7770ab`); daily cron, unverifiable until ~05:45Z tomorrow |
| `etf-forward-tracker.yml` | 05:44:23Z | `[REGRESSION-FAIL] ET-05: replay n=407 vs hub n=406; replay end=2026-12-07 vs hub end=2026-11-30` | **open** — not in #1635's file list; root-cause agent running |
| `hc-parity.yml` | 2026-12-07T15:56Z | `picks=3500 divergent=1` | **open** — weekly cron (`55 15 * * 1`), next slot Dec 14; root-cause agent running |

So of five, **three are already fixed by commits that landed after the run being reported**, one is a stale-hub
data defect, one is a one-in-3500 JS/Python parity divergence. `quan-engine-live` (MySQL 4/5 rows at 22:16Z) was
re-run and is `in_progress` at snapshot time; it is not in the five.

## 3. Regressions

None. All 21 workflows fixed during this cycle report `success` in `live_main_latest` except `alpha-engine-fast`,
which was mid-run (`in_progress` at 22:29Z), not red. The `review_verdicts` table agrees with the main view:
five RED rows, exactly the five above.

## 4. Blind-gate check — the estate is green in places it is not working

`master-picks-health.yml` is `success` on all five main runs today, and run 48159299556's log is:

```
python signal_aggregator/send_health_score.py
WARNING:__main__:Health score send error (non-fatal): No module named 'signal_aggregator'
```

Status green, zero work done: the import fails, the exception is swallowed as non-fatal, and the health score is
never computed. The same shape applies to any `python path/to/script.py` step without repo-root `PYTHONPATH`;
the guard in PR #1688 finds **13 such invocations across 12 workflows today** (502 invocations scanned).

The tracker is starting to catch this class: the new `silent_errors` table carries 31 rows at this snapshot —
`multi-asset-scanner.yml` ×20, `gha-failure-digest.yml` ×4, `genome-daily-pipeline.yml` ×3, `picks-now-refresh.yml`
×2, `copy-trader-intelligence.yml` ×1. Those are green runs that logged errors. They are the real quality backlog,
not the five reds.

## 5. Findings are still not failures (schema landed, classifier not)

`findings` now carries `run_conclusion` — the column asked for in the cycle evidence appendix — and the fresh data
confirms the earlier measurement at a larger scale: **1,092 of 1,130 findings sit in runs that succeeded**
(23 in failures, 15 in cancelled), 385 of them severity `high`. Until PR #1646 merges, `high` still means "the
pattern is alarming", not "the run failed".

## 6. Not-run set (20) — unchanged in kind, and now enumerated by the tracker itself

`_dynamic-runner-template`, `_schedule-fields` (reusable), `db-password-leak-guard`, `db-secret-scan`,
`gha-scan-job` (reusable), `masking-policy-lint`, `mermaid-test-deploy`, `ops-arm64-fleet-validation`,
`ops-laptop-ssh-setup`, `ops-laptop-ssh-tunnel`, `ops-laptop-wsl-addkey`, `ops-laptop-wsl-probe`,
`prereg-denominator-guard`, `quant-auditor-fast-pr`, `queue-probe-max`, `queue-probe-single`,
`resolver-step7-apply`, `strategy-performance-no-regression`, plus two GitHub-managed `dynamic/*` rows.
Wire-or-delete verdicts and an applicable patch set are in progress; a guard that never executes is not a guard.

## 7. What is still genuinely open

1. `etf-forward-tracker` — ET-05 hub one week stale (n 406 end 2026-11-30 vs replay 407 end 2026-12-07).
2. `hc-parity` — one divergent pick of 3,500 between `hc_filter.js` and `tools/hc_gates_python.py`; red until Dec 14.
3. `quan-engine-live` — MySQL audit accepted 4 of 5 expected rows (`status=partial`, run `aadec462`).
4. 20 never-run workflows, several of them guards.
5. Two unowned tooling gaps: `gha_queue_audit` computes `queued_stuck` from the recency scan (reports 0 while
   zero-job phantoms persist), and `branch-large-file-dup-guard` fires per push across ~39% of 400 live branches.
6. PR queue discipline: #1688 (PYTHONPATH, 12 workflows) → #1666 rebased to its two files → #1646 (classifier).

## 8. Verification commands used

```
ssh eaguiar2015@192.168.2.52 "sqlite3 reports/gha_tracker/gha_job_tracker.sqlite3 '.backup /tmp/ght_fresh.sqlite3'"
scp eaguiar2015@192.168.2.52:/tmp/ght_fresh.sqlite3 tracker_snapshot_fresh.sqlite3
sqlite3 tracker_snapshot_fresh.sqlite3   # live_main_latest, review_verdicts, silent_errors, findings.run_conclusion
gh api repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/workflows/<f>/runs?branch=main&per_page=2
```
