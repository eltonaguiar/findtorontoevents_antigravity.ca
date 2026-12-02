# Decision: the three duplicate GHA QA tools

**Date:** 2026-12-02
**Branch:** `buffy/gha-tools-review-20261202` (based on `main`)
**Split out of:** PR #1338, which now carries only the wired workflow fix.

These three files were rescued from `/tmp` worktrees during a disk reclaim. They were reviewed against `origin/main` and **not** merged into #1338, because two of them duplicate tools that main already runs, and the third duplicates the *purpose* of four existing tools. This branch exists so the work is not lost while the decision below is made deliberately.

| File | Lines | Verdict |
|---|---|---|
| `tools/gha_workflow_audit.py` | 1,226 | **DROP** |
| `tools/gha_qa.py` | 2,241 | **CONSOLIDATE, do not add as-is** |
| `tools/gha_qa_symbols.py` | 1,009 | **CONSOLIDATE with the above** |

## 1. `tools/gha_workflow_audit.py` — drop

It is the same tool as `scripts/gha_workflow_audit.py` (839 lines), rebuilt on a different transport:

| | `scripts/` (on main) | `tools/` (this branch) |
|---|---|---|
| Live-wired? | **Yes** — `.github/workflows/gha-workflow-audit.yml:50` runs it | No — no workflow or script invokes it |
| Named as source of truth? | **Yes** — `scripts/gha_cadence_registry.py:24` ("consolidated from `scripts/gha_workflow_audit.py`") and `scripts/gha_cron.py:4` | No |
| Transport | `requests` + `GITHUB_TOKEN` | `gh` CLI |
| Persistence | none | SQLite ledger (`connect_db`, `upsert_workflows`, `recompute_workflow_stats`, `sync_latest_runs`, `write_digest`) |

Both parse every workflow YAML, derive the cron interval, fetch runs and jobs, scan run logs, classify staleness/failure and render a markdown report. Two unrun implementations of one audit is how two answers start disagreeing.

**Why drop rather than merge:** the SQLite ledger is the only thing the `scripts/` copy lacks, and it is not worth a second audit implementation. If the ledger is wanted, port `upsert_workflows` / `recompute_workflow_stats` into `scripts/gha_workflow_audit.py` as its own change, repoint nothing (it is already wired) and delete this fork. If the ledger is not wanted, delete this file.

## 2. `tools/gha_qa.py` + `tools/gha_qa_symbols.py` — consolidate

This is **not** copied code. `gha_qa.py` has 39 top-level definitions and shares exactly one name (`fetch_run_jobs`) with any tool on main. The names are all different. The duplication is at the level of the question each part answers:

| `gha_qa.py` | Existing tool on main that already answers it |
|---|---|
| `triage` subcommand | `tools/gha_triage.py` — per-workflow failure rate, duration, minutes burned, last failing step; it documents the same `gh`-CLI-not-env-token choice |
| `logs` subcommand | `tools/gha_log_sweep.py` (+ `gha_latest_run_log_audit.py`, `gha_coe_fatal_scan.py`) — "a success run proves the job did not fail, not that the job did the work" |
| `inventory` subcommand | `tools/gha_quality_framework.py` layer A (+ `gha_phase1_inventory.py`) — parse every workflow, record triggers, cron, permissions, timeouts, secrets, pins |
| `report` subcommand | `tools/gha_state_report.py` — runs, streaks, steps, log findings |
| health/staleness | `tools/gha_health_audit.py` (R1-R12) already owns "what is broken now" |

**One genuinely new axis:** this tool operates over a *multi-repo estate* (`DEFAULT_REPOS`). Every existing tool is single-repo. That capability does not exist on main.

**It is also unwired and untested.** No workflow on #1338 calls it, and `tests/test_gha_error_sweep_classify.py` — the only new test in that branch — covers `gha_error_sweep`, not this.

**Why consolidate rather than add:** shipping it as-is creates a *third* answer to questions already answered twice. The useful path is to fold the multi-repo axis into `gha_triage.py` / `gha_quality_framework.py` (which already own those questions), or to land it only with (a) an owning workflow that runs it and (b) an explicit decision that it supersedes `gha_triage.py` / `gha_log_sweep.py`.

## What to do next

1. Decide whether the SQLite ledger in §1 is worth porting. If yes, port it into `scripts/`; if no, delete `tools/gha_workflow_audit.py`.
2. Decide whether the multi-repo axis in §2 is worth having. If yes, it needs a workflow that runs it and a consolidation plan against `gha_triage.py`. If no, delete both files.
3. Do not merge this branch until one of those is answered — it is a holding pen, not a deliverable.

**Verification:** all three files `py_compile` clean; the definition-set comparison and invocation greps above were run against `origin/main` at `e3686253f565`.
