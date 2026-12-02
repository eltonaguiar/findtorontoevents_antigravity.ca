# GHA Fleet Protocol — 2026-12-01

Operational rules for the GitHub Actions fleet (400+ workflows in this repo).

## Masked step failures (`continue-on-error`) and when to report them

A step with `continue-on-error: true` that exits non-zero still lets its job —
and the whole run — conclude `success`. The failure is swallowed, the badge is
green, and the defect ships. This is not hypothetical: five workflows were
concluding `success` while their real work failed, and `alpha-engine-live.yml`
exported `DB_PASS` while the script read `AUDIT_DB_PASS`, so every run
authenticated with the literal default and hit MySQL 1045 Access denied for
months inside a green run.

Two facts make this easy to miss, and worth reporting explicitly:

1. The GitHub REST jobs endpoint does **not** expose the mask. A step that
   failed under `continue-on-error` is returned with `"conclusion": "success"`,
   and steps have no `outcome` field in either the run-jobs or single-job
   endpoint. The failure is only visible in the raw runner log
   (`##[error]Process completed with exit code N.`).
2. `continue-on-error` without a paired report is therefore a **silent no-op**:
   it does not fail the run, and it does not tell anyone the step failed. The
   workflow "succeeds" while producing nothing.

Rule: `continue-on-error: true` is allowed only for genuinely best-effort steps
(advisory scanners, non-blocking enrichment), and every such step must be paired
with reporting — either a `::warning`/`::error` annotation the step emits when
it fails, or the step-level reporter below. `continue-on-error` with no report
is a linter violation (`scripts/lint_workflow_masking.py`) and a runtime blind
spot.

### Reporter: `scripts/gha_step_outcome_report.py`

Surfaces masked step failures in green runs. It detects three shapes: a step
whose log shows a non-zero exit while its job concluded `success` (the
`continue-on-error` case), a step whose jobs-endpoint `conclusion` is `failure`
inside a successful job, and a job that failed while the run concluded
`success`.

```bash
# One run
python scripts/gha_step_outcome_report.py --repo owner/name --run-id 12345

# Latest run of a workflow, gating the workflow on masked failures
python scripts/gha_step_outcome_report.py --repo owner/name \
  --workflow .github/workflows/worldclass-pipeline.yml --strict
```

`GITHUB_TOKEN` is read from the environment. Output is a table on stdout, one
`::warning::` per failure, and a "Masked step failures" markdown section appended
to `$GITHUB_STEP_SUMMARY` when set. Exit codes: `0` report-only (default), `1`
with `--strict` when a masked failure exists, `2` on usage errors (missing token,
unknown run).

**When to use it:** as the final step (`if: always()`) of any workflow that has
`continue-on-error` analytics or enrichment steps, so a masked failure is at
least surfaced as a `::warning::` annotation and in the run summary. Keep it
non-blocking (`--strict` off) for best-effort pipelines; use `--strict` where the
pipeline's correctness is supposed to be enforced.
