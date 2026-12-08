# Consistency Guards: what the badge claims vs what it runs (2026-12-08)

Issue #1551 comment 7507081136. Card `t_15eef9fe`.

## Before

| | |
| --- | --- |
| workflow name | **Verification Tests** |
| job | `verification-tests` |
| files executed | **10** of **800** `tests/test_*.py` (1.2 %) |
| assertions executed | **135** (`135 passed in 4.52s`) |
| workflow run | `47993679745` (push, success) |
| tests collected in the tree | **not measured by any workflow** |
| other CI test surface | `ci.yml` runs **zero** tests |

A badge reading "Verification Tests / success" therefore reported the verdict of ten
guard files, not of the suite. The execution was honest — no skips, no deselections,
no `continue-on-error` — the **name and the scope** were the defect.

## After

| | |
| --- | --- |
| workflow name | **Consistency Guards** |
| job | `consistency-guards` |
| files executed | the same **10** guards, defined once in `GUARD_FILES` |
| assertions executed | **135 passed** (unchanged, still blocking) |
| measurement step | `python3 tools/collect_test_inventory.py --collect-only tests/` |
| tests collected | **9,362** |
| collection errors | **0** |
| test files under `tests/` | **805** |
| collect-only runtime | **16.7 s** (nothing executed) |
| job summary | selected 135 / passed 135 / failed 0 / deselected 0 / collected 9,362 |

Runs (both `push` on `main`, success):

- `47997168216` at `1a509ae` — 135 passed in 3.64 s; 9,331 collected, 0 errors, 12.63 s.
- `47998695358` at `d52ce105` — 135 passed in 5.60 s; 9,362 collected, 0 errors, 16.74 s;
  the step log carries the rendered summary (`job summary now: 509 bytes`).
- `47999063999` at `81d85d1` — the tip that carries this document: 135 passed in 5.72 s;
  9,377 collected, 0 errors, 21.18 s, 806 test files.

The collected count moves as `main` grows (9,331 → 9,348 → 9,362 → 9,377 across four
runs in twenty minutes), which is why it is published per run rather than pinned in a
doc — **the number to quote is the one in the latest job summary**, not this table.

**135 of 9,362 = 1.44 %.** That is the number the badge now sits next to.

## Why a collect-only call needs a wrapper

A single `pytest --collect-only -q tests/` is not an honest measurement on this repo.
Several modules call `sys.exit()` at import (the deliberate LOUD env-delta guards), and
pytest responds by either aborting the session (`INTERNALERROR … SystemExit`) or by
reporting one collection error and stopping. Measured locally with the repo's deps
absent: **59 tests collected** for a tree that holds **8,148** — a clean-looking number
that is off by two orders of magnitude.

`tools/collect_test_inventory.py` detects both shapes, records the offending file,
`--ignore`s it and re-runs (bounded), and reports the aborts instead of swallowing them.
It also refuses to publish "0 collected" when pytest failed before collecting anything
and the error names no test file (`ERROR ..\..\..\.. - FileNotFoundError`), which is a
broken environment, not an empty tree.

## What was deliberately not done

- The ten guards were not deleted, weakened, deselected, or moved out of the blocking
  path: a guard failure still fails the job (the `Verdict` step re-fails on the captured
  exit code, because a failing step would otherwise skip the measurement).
- No full-suite job. 9,362 tests at 16.7 s for *collection alone* is the first
  measurement; a blocking execution needs a time budget and this number in hand first.
  Measured 2026-12-08 in `full_suite_runtime_decision_2026-12-08.md`: 3.4-4.7 min of
  execution, decision **nightly only, non-blocking** — the per-push `ci-tests` job
  already runs four trees (median 645 s), so no second blocking suite was added.
- Collection errors do not redden the badge: the measurement is non-blocking by design,
  and an incomplete measurement surfaces as `::warning::` plus `INCOMPLETE` in the
  summary rather than as a silent pass.
