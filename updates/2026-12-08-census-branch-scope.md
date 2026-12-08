# Census "latest run" was read from any branch, so half its reds were not reds (2026-12-08)

## What the tracker said

`reports/gha_workflow_census.json` (18:24:46Z) reported 12 ACTIVE workflows whose
latest run failed. Six of the twelve had never failed on `main` - their "latest
run" was a run on some other branch:

| Workflow | Run the census called "latest" | Branch |
|---|---|---|
| Automated Reporting | 48102292752 `push` failure | `fix/gha-scheduled-failures-20261208` |
| Smart Money Intelligence | 48102277933 `push` failure | same |
| World-Class Intelligence Daily Pipeline | 48102287384 `push` failure | same |
| World-Class Algorithm Pipeline | 48102289921 `push` failure | same |
| Ops - laptop sshd in WSL + reverse tunnel | 45781436167 `push` failure | `ops/laptop-ssh` |
| Ops - laptop SSH setup | 45780533385 `push` failure | `ops/laptop-ssh` |

Every one of those four scheduled workflows had a green scheduled run on `main`
the same day (08:44Z, 11:22Z, 11:30Z, 20:45Z). The two Ops entries were stale
November failures on an ops branch that can never clear, because nothing on
`main` will ever replace them.

This is the failure mode the census was written to prevent - a workflow being
reported in a state that is not a measurement of the thing it names - except here
the artifact was right and the *query* was measuring the wrong population.

## The defect

    GET /repos/{repo}/actions/workflows/{id}/runs?per_page=1&exclude_pull_requests=false

No `branch=` parameter. "Latest run" therefore means the newest run on **any**
branch, and a failed push run on an open pull-request branch becomes an ACTIVE
red of a workflow whose every run on `main` is green. `exclude_pull_requests`
does not cover it: these were `push` runs on branches, not `pull_request` runs.

## The fix

- `latest_run(gh, repo, workflow_id, branch=None)` sends `&branch=<url-encoded>`
  (encoded, so a branch name containing `/` cannot corrupt the query).
- `fetch_census(..., branch=DEFAULT_BRANCH)` threads it through every
  per-workflow call.
- `--branch` defaults to `AUDIT_BRANCH` or `main`; `--branch ''` restores the old
  any-branch behaviour for someone who genuinely wants estate-wide runs.
- The report records `scope_branch` and the summary prints it, so a statement
  about `main` can no longer be mistaken for a statement about the whole estate.
- `gha-workflow-census.yml` calls the tool with no arguments, so it picks up the
  `main` scope with no workflow edit.

## Regression test

`tests/test_gha_workflow_census_branch.py` (stdlib `unittest`, no deps) rebuilds
the incident against a fake API: the `branch=main` query answers with the green
scheduled run, the unfiltered query answers with a failed PR-branch push run.

- the branch is sent, and a slashed branch is percent-encoded;
- omitting the branch keeps the old any-branch behaviour (the escape hatch is
  tested, not assumed);
- every per-workflow query in a census carries `branch=main`;
- the report built from that data does **not** list the workflow in `red_active`,
  and records `conclusion=success`, `event=schedule`, `head_branch=main`.

    python -m unittest tests.test_gha_workflow_census_branch   -> Ran 4 tests, OK

## What this does not claim

The four scheduled workflows' branch push runs did fail - at `startup_failure`
with zero jobs - because an earlier revision of that branch carried an invalid
`timeout-minutes` on `uses:`-only jobs. That was reverted and the workflows
themselves needed no change; all six were re-dispatched on the branch and started
normally (eq-forward 48168566690, etf-forward 48168581966, automated-reporting
48168590856, smart-money 48168597774, worldclass-intelligence 48168606221,
worldclass-pipeline 48168614995). The census is what kept reporting them red
afterwards, and that is what this change fixes.

The other six reds in that snapshot were real on `main` (EQ/ETF forward trackers,
`gha-quality-framework`, Dependabot dynamic, and two `workflow_dispatch` ops
workflows) and are unaffected by this scope change.

## Follow-up found while verifying (not fixed here)

`eq-forward-tracker.yml`, dispatched as run 48168566690 on the fix branch:

    5  Replay rules, fill panel, emit forward observations   completed success  21:45:11Z
    6  Commit state + observations when materially changed   in_progress        21:45:15Z

The gate passed; the commit step then sat on `git push` for over 25 minutes, and
the run was reported `cancelled` at 22:09:38Z - 25m19s after the job started,
i.e. the job's `timeout-minutes: 25` is the only thing that ends it. Same step runs daily on the
cron, so a hang there is recorded as a timeout instead of the green gate result
it produced. Needs its own investigation.
