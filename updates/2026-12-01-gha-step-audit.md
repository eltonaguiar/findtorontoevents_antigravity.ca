# GHA audit by step conclusion, not job verdict

**Date:** 2026-12-01 · `tools/gha_step_audit.py`, `tests/test_gha_step_audit.py`

## What was broken

I classified `deploy-riseoftheclaw.yml` as structurally broken from its **job
verdict** plus a plausible story about `build_type: legacy`. Step-level evidence
says it is fine: 21 steps, `Deploy to GitHub Pages` = success, site HTTP 200,
7/8 recent runs green. The gh-pages rewrite is withdrawn
(`updates/2026-12-01-PUSH-INSTRUCTIONS.md`).

A job-level `conclusion` hides two distinct failures, so this audit reads
`gh run view <id> --json jobs` and classifies on **step** conclusions:

1. **Green job whose real work never ran.** A step guarded by
   `if: secrets.X != ''` is `skipped` when the secret is missing; the job still
   passes. The workflow is a no-op that looks healthy.
2. **Green job that tolerated a failure.** `continue-on-error: true` turns a
   failing step into a passing job.

## What changed

- `tools/gha_step_audit.py` — new. Classifies every workflow as `RED_NOW`,
  `GREEN_BUT_SKIPPED`, `GREEN_NO_WORK_OK`, `GREEN_PARTIAL`,
  `GREEN_BUT_TOLERATED`, `DISABLED`, `DEAD`, `NO_RUNS`, `GREEN_CLEAN`.
- `tests/test_gha_step_audit.py` — 9 tests, no network.

## Findings

### 1. The Pages "breakage" was my error, now confirmed twice

`deploy-riseoftheclaw.yml` → `GREEN_CLEAN`. No skipped substantive step, no
tolerated failure.

### 2. My audit under-counted red workflows: 4 reported, 11 actual

`ci.yml`, `db-freshness-guardian.yml`, `forward-observations-ingest.yml` were
correctly flagged. Seven more were not:

`clear-channel-command.yml`, `db-sync-to-mirror.yml`, `gate-config-emit.yml`,
`ops-laptop-ssh-setup.yml`, `ops-laptop-ssh-tunnel.yml`, `fetch-movies-v3.yml`,
`sign-coherence-gate.yml`, `won-pnl-contradiction-backfill.yml`.

(The original audit only counted runs inside a recent window, so anything that
failed a few days ago and stopped being scheduled never appeared.)

### 3. The inverse failure mode is NOT present — a negative result

30 workflows looked like "green but a substantive step was skipped". All 30 were
legitimate once the `if:` clause and the triggering event were checked:

| workflow | why the skip is correct |
|---|---|
| `alpha-engine-live.yml` | `id: mode` writes `mode=full-cycle` on cron; `Generate new picks` is gated on `generate-only`. 17 other substantive steps ran. |
| `validation-gates.yml`, `walkforward-gate.yml` | latest run was `pull_request`; the skipped step is the one named "informational on push/cron". |
| `ml-model-autotraining.yml` | `Check training conditions` → `needs_training=false` → every training step skips and `Skip notification` runs. A designed no-work path. |
| `crypto-smart-picks.yml`, `kimi-feb172026-live.yml` | same `steps.mode.outputs.*` dispatch pattern. |

**Zero confirmed green no-ops.** The naive rule ("a substantive step was
skipped ⇒ broken") produces 30 false positives; the tool now requires *both*
"no substantive step succeeded" *and* "no explicit no-work step", which separates
`GREEN_BUT_SKIPPED` from `GREEN_NO_WORK_OK`.

### 4. A disabled workflow resolves an open todo

`db-secret-scan.yml` ("DB Secret Scan") is `state: disabled_manually`, last run
2026-06-05, both runs failures. It is superseded by `secret-scan.yml`, which is
active and 4/4 green (latest 2026-12-01T04:16Z). Leave it disabled.

This also caused a scare: `secret-scan.yml` and `db-secret-scan.yml` collide on a
naive suffix match, and `gh run list --workflow=` with an empty value silently
returns the **repo-wide** run list. Both are now guarded.

### 5. Dead and never-run

- `strategy-performance-no-regression.yml` — last run 187 days ago (`DEAD`).
- Never run: `gha-scan-job.yml`, `resolver-step7-apply.yml`,
  `_dynamic-runner-template.yml`, plus 2 GitHub-managed dynamic workflows.

## Bug found in the tool itself, and fixed

The first full run wrote a report claiming **383 of 410 workflows had never
run**. They had; the GitHub API quota was spent, every lookup returned empty, and
the classifier reported that emptiness as `NO_RUNS`. The tool was doing the exact
thing it exists to catch.

`gh_json` now raises `RateLimited` on a 403 / "rate limit", and `main()` aborts
with exit 2 **without writing a report**. Verified live while rate-limited: no
files written, no false report.

## Verification

```
python3 -m pytest tests/test_gha_step_audit.py -q   → 9 passed
python3 tools/gha_step_audit.py                     → aborts, writes nothing (quota spent)
```

The 410-workflow report was generated once successfully (counts: 346 clean,
29 partial, 13 disabled, 11 red, 5 never-run, 4 in-progress, 1 no-work, 1 dead)
and was then clobbered by the rate-limited re-run. It has been deleted rather
than left as a false artifact; regenerate after the quota resets:

```bash
gh api rate_limit --jq '.rate.reset'   # epoch seconds
python3 tools/gha_step_audit.py        # writes reports/…json + research/…md
```
