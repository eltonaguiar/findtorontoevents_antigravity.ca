# Zero-job run guard: catching the class that has killed three workflows

## What breaks

A workflow file that cannot be parsed (nested conflict markers, a duplicated YAML key) still produces a **run** on the
next trigger. GitHub creates it, parses nothing, executes nothing, and marks it `failure` with `total_count: 0` jobs.
There is no job log, because there are no jobs - so every method this repo uses to review Actions (log tails, `--log-failed`,
stored gzip logs) reads **nothing** and sees no defect.

Three confirmed instances on `main`:

| workflow | symptom | cause |
|---|---|---|
| `money-ready-registry-gate` | 2 runs, 0 jobs (`48265967321`, `48284872209`) | nested conflict markers, file repaired 2026-12-09 |
| `master-picks-health` | "GitHub refused to start any job" | duplicated `PYTHONPATH` key, recorded in the file's own comment |
| `sign-coherence-gate` | 2 runs, 0 jobs (`48265886549`, `48284595888`) | nested markers at `73ce5df9` / `ce4e7c97`; repaired, validated by run `48447745569` |

All three arrived through a merge step writing markers or a duplicate key into `.github/workflows/`.

## What this adds

`tools/check_zero_job_runs.py` + `.github/workflows/zero-job-run-guard.yml` (hourly, minute 23).

- Lists the last 300 runs, takes the failures, asks the API how many jobs each has, and reports any with **0**.
- Bounded: `--max-job-lookups 45`, `--pages 3` - roughly 48 API calls per hour.
- `::error` per finding naming the file, run id, sha and the parse-check to run.
- `--self-test` proves the detector flags a zero-job failure, does **not** flag an ordinary failure, and honours the
  lookup cap (a cap that silently passes would be the same false gate this tool exists to prevent).
- Exit 0 clean, 1 findings, 2 could not evaluate - so "the API was unreachable" can never render as "clean".

## Evidence, and what is not yet proven

- `--self-test` passes (run locally and again as step 2 in the workflow).
- Live scan against this repo at 2026-12-10T01:40Z: 300 runs, 9 failures, jobs looked up for all 9, **0 zero-job
  findings** - the two known instances predate the 300-run window, so a clean result here is correct rather than a
  detector that never fires (the self-test covers that case).
- The detector logic was exercised end to end; the CLI's own `gh` subprocess path could not be executed from a child
  Python on the author's Windows host because `gh` resolves to a WindowsApps binary that raises `WinError 5` when spawned
  from a child process. On a Linux runner `gh` is `/usr/bin/gh` from the preinstalled image, so the workflow path is the
  one that gets exercised on every dispatch.

## Why a workflow and not a corpus gate

The corpus lives in `GHACTIONS`, whose repository has no secrets, so a cross-repo scan there would need a token that does
not exist - a job that cannot run. In this repo the built-in `GITHUB_TOKEN` already carries `actions: read`, so the guard
is self-contained and its failure means something.
