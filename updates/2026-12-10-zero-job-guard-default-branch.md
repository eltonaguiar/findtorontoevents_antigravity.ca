# zero-job guard: judge the default branch, not other agents' feature branches

**Date:** 2026-12-10. The guard was correct and still wrong: it failed on `main` for three zero-job runs that all came from **branch pushes**.

## What it reported

```
scanned 300 runs; looked up jobs for 6 failures; zero-job runs: 3
ZERO-JOB .github/workflows/rapid-validation-CLAUDECODE_Feb152026.yml run 48579919311
ZERO-JOB .github/workflows/_dynamic-runner-template.yml          run 48576198511
ZERO-JOB .github/workflows/_dynamic-runner-template.yml          run 48574947130
```

Every one of those was `event=push` on a **feature branch** (`fix/cross-aggregator-unmask`,
`fix/battleground-ftp-change-detection-20261210`) carrying an out-of-date copy of a file whose null-key defect was already fixed on `main`
(#2061). A zero-job run is real — GitHub could not parse the file — but the branch that pushed it already reports that failure on its own head.

## Why that matters

A gate that reddens `main` because of other people's branches gets ignored, which is how a real unparseable file on `main` would slip through. This
repo has already burned a gate that way (the silent-step ratchet sat permanently red until it was re-baselined today).

## Change

`tools/check_zero_job_runs.py` gains `--all-branches` (opt-in). By default it reads the repo's `default_branch` and filters the run list to it,
printing the scope line so the filtering is visible rather than silent:

```
scope: main only (154 of 300 runs)
```

## Verification — both directions against the live repo

| invocation | result |
|---|---|
| default | `scope: main only (154 of 300 runs)` → `zero-job runs: 0`, **rc 0** |
| `--all-branches` | `300 runs` → `zero-job runs: 3`, **rc 1**, the three branch runs named |

`--self-test` still passes (`zero-job failure flagged, ordinary failure not, cap honoured`).

The real detection is unchanged: an unparseable workflow **on main** produces a zero-job run with `head_branch=main`, so it is still caught. What is
no longer caught is a stale branch's own failure, which the branch reports itself.
