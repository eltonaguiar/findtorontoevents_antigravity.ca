# 2026-12-08 — `verification-tests` renamed to Consistency Guards, and the tree is now counted

## The claim was bigger than the job

The badge read **Verification Tests / success**. The job ran ten files:

```
135 passed in 4.52s
```

`tests/test_*.py` on `main`: **800**. Invoked: **10 (1.2 %)**. No workflow executed the
other **790**, and `ci.yml` runs zero tests — so the repo's whole CI test surface was
135 assertions. The execution was honest (no skips, no deselections, no
`continue-on-error`); the name and the scope were the defect.

## What changed

- **Renamed** `.github/workflows/verification-tests.yml` to `name: Consistency Guards`,
  job `consistency-guards`. The published claim now matches what runs.
- **The ten guards are unchanged** and still blocking: same files, same command,
  defined once in the job-level `GUARD_FILES` env so the executed set and the
  reported set cannot drift.
- **New measurement step**: `python3 tools/collect_test_inventory.py --collect-only tests/`
  runs `pytest --collect-only` (executes nothing) and writes
  selected / collected / passed / deselected, every collection error and every
  session-aborting file into the job summary.
- **New tool**: `tools/collect_test_inventory.py`. A single
  `pytest --collect-only -q tests/` is not honest on this repo: a module that calls
  `sys.exit()` on import aborts the entire pytest session and pytest reports only the
  tests collected before it. Measured locally: **59 tests collected** for a tree that
  holds **8,148**. The tool records each aborting file, `--ignore`s it, re-runs, and
  prints the aborts instead of swallowing them.
- **New tests**: `tests/test_collect_test_inventory.py` (parser + a real
  session-aborting module, end to end) and `tests/test_consistency_guards_workflow.py`
  (contract: name, guard set, collect-only step, and the verdict bash executed with
  exit codes stubbed so a failed guard still fails the job while an incomplete
  measurement only warns).

## Local measurement (Python 3.14, repo deps not installed)

| metric | value |
| --- | --- |
| test files under `tests/` | 801 |
| tests collected (after excluding aborting modules) | 8,148 |
| collection errors | 116 |
| files whose import aborts the pytest session | 2 |
| collect-only runtime | ~51 s (3 pytest invocations) |

The CI number (Python 3.11 + `requirements.txt`) is published in the job summary of
every run. It is a measurement, not a gate: collection errors do not redden the badge.
The full-suite decision waits for that number — this change deliberately does not run
790 files blocking.

## Deliberately not done

- The ten guards were not deleted, weakened, or deselected.
- No full-suite job was added; the collected count and its runtime come first.
