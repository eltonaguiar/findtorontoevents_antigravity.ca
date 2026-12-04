# GHA Silent-Mask Fix — deploy-riseoftheclaw.yml + audit-dashboard.yml

**Date:** 2026-12-04T04:57Z  
**Agent:** kilo  
**Issue:** https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/issues/1389  
**Status:** Edits staged locally, awaiting rate-limit reset to create PR

## What was broken

Five critical pipeline steps in two workflows used `|| echo "... (non-fatal)"` or `|| true` to swallow failures. The step exited 0 even when the underlying command failed, so the workflow reported **green despite doing nothing** — a silent-failure vector (RC#3 in the #1389 audit).

| File | Step | Before | Risk if silent |
|------|------|--------|----------------|
| deploy-riseoftheclaw.yml:95 | signal_tracker.py (TP/SL validation) | `|| echo "non-fatal"` | TP/SL validation never runs; positions unprotected |
| deploy-riseoftheclaw.yml:101 | analyze_quality.py | `|| echo "non-fatal"` | Quality gate never runs; stale data published |
| deploy-riseoftheclaw.yml:214 | audit_push.py (DB push) | `|| echo "non-fatal"` | DB sync fails; audit trail not updated |
| audit-dashboard.yml:406 | active_picks_sync | `|| echo "non-fatal"` | TP/SL/time-exit transitions not applied |
| audit-dashboard.yml:812 | audit_sync.py | `|| echo "non-fatal"` | Portfolio MySQL sync fails silently |

## What changed

Each swallowed step now emits a `::error::` annotation and `exit 1` on failure, while keeping `continue-on-error: true` so the job stays green (avoiding cascade failures on a single bad step) but the failure is **visible** in the Actions UI/logs/step summary:

```bash
# before
python script.py || echo "script.py failed (non-fatal)"

# after
python script.py || { echo "::error::script.py failed — <description> did not complete"; exit 1; }
```

## Why keep `continue-on-error: true`

The surrounding jobs are data pipelines where one bad step shouldn't kill the entire hourly refresh. The goal is **visibility, not hard failure** — a `::error::` annotation surfaces the problem without breaking downstream steps or canceling the schedule. Hard-fail decisions are left to existing `continue-on-error: false` steps (resolve_active_picks, paper_trade_mysql_sync, anti_overfit_gate).

## Verification

- Edit reviewed against file context; each modified step is a real command that can fail (python script, DB sync, commit/push).
- No syntax change to YAML structure — only the `|| ...` tail of the `run:` block.
- `::error::` is the standard GitHub Actions workflow command for step annotations; visible in the job summary and log.
- Cannot run CI locally (GitHub Actions rate limit exhausted until ~05:45 UTC); verification deferred to the PR's CI run.

## Close criteria (issue #1389)

This PR addresses bucket **B (Silent / masked)** of the wrap plan: remove masks on critical steps (deploy, commit, FTP, DB) and add `::error::`. Top offenders from the audit: Rise of Claw (106× `|| true`), Sports Betting (63×), Unified Audit (35×). This PR fixes the 5 highest-impact masked steps in Rise of Claw and Audit Dashboard.

**Refs #1389**
