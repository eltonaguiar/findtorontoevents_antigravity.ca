# Full-suite runtime: measured, then decided (2026-12-08)

Card `t_0929fede` (parent `t_15eef9fe`). Issue #1551 comment 7507081136.
Sits beside `consistency_guards_scope_2026-12-08.md`.

## The number nobody had

`Consistency Guards` collects `tests/` and executes nothing: **9,377 tests in 21.18 s**
(run `47999063999` at `81d85d1`). Collection time says how big the tree is, not how long
it takes to run, and the runtime is the only number that decides whether a full-suite
job may block anything.

`.github/workflows/full-suite-timing.yml` now measures it — `workflow_dispatch` and a
schedule only, `continue-on-error: true`, its own `concurrency.group`, `timeout 1500`
around an inner 1440 s budget — and publishes the wall clock, pytest's own summary
line, and every failure bucketed by exception class into the job summary. Two runs
have executed the whole tree since it landed:

| run | sha | pytest summary (verbatim) | wall clock | job | exit |
| --- | --- | --- | --- | --- | --- |
| `48003845131` | `d71f98bd` | `2 failed, 9409 passed, 74 skipped, 2 xfailed, 3 warnings in 198.34s (0:03:18)` | **201.2 s** | 259 s | 1 |
| `48005754053` | `49a6123` | `2 failed, 9428 passed, 74 skipped, 2 xfailed, 3 warnings in 276.97s (0:04:36)` | **279.6 s** | 344 s | 1 |

Both on `ubuntu-latest`, Python **3.11** (the interpreter `ci-tests` also gates),
`pytest tests/ -q -p no:cacheprovider --tb=line` after `requirements.txt` is installed.
The `--tb=line` substitution changes traceback formatting only; the selection and the
summary line are the plain command's, and the exact argv is printed in the summary.

## The 9,377 figure is collection, not execution, and not the gating population

Three different populations are easy to conflate, so they are pinned here:

| surface | what runs | items | evidence |
| --- | --- | --- | --- |
| `Consistency Guards` | `pytest --collect-only tests/` — collection only | **9,377** collected | run `47999063999` @ `81d85d1` |
| `full-suite-timing` | whole `tests/` **unfiltered** — every marker, every quarantined test | **9,506** = 9,428 passed + 2 failed + 74 skipped + 2 xfailed | run `48005754053` |
| `ci-tests` (per push, gating) | `tests/ paper_trading/tests/ alpha_engine/tests/ tools/tests/`, `-m "not integration and not network"`, 69 known-drift deselect entries (87 tests deselected) | **9,822** = 9,666 passed + 67 skipped + 87 deselected + 2 xfailed | run `48001550409` @ 06:21Z |

The card's 9,377 measures `tests/` at one commit; the tree grows ~30 tests per 10 min,
so the executed population two hours later is larger. Nothing here quotes a laptop:
without `requirements.txt` the same tree yields **8,148 collected + 116 collection
errors** (parent doc, `collect_test_inventory`), which is an environment, not a suite.

## The two failures are stable, and neither is a new regression

Both runs failed on exactly the same two tests, so the red is deterministic:

| test | class | bucket | why the gate never sees it |
| --- | --- | --- | --- |
| `tests/test_pf_registry_tournament_db.py::test_tournament_loader_transforms_db_rows` | `AssertionError` (`assert 0 == 2`) | assertion | already quarantined: `ci-tests.yml` known-drift list, line 225 |
| `tests/test_combined_book_reproduction.py::test_research_dataset_reproducible_subset` | `ValueError: Invalid frequency: ME` | other | marked `@pytest.mark.network` + `@pytest.mark.integration`, deselected by `-m "not integration and not network"` |

**Environment failures: 0.** No missing module, no unreachable service, no unreadable
file, no timeout — both runs completed the whole tree inside budget.

The `ValueError` is a dependency-version defect, not an assertion about behaviour:
`combined_book/research.py:27,32` calls `.resample("ME")`, which is a pandas **>= 2.2**
alias, while `requirements.txt` pins **pandas==2.1.4**. The repo already knows this —
`tests/test_combined_book_sleeves.py:17-20` documents it and switched its own module to
`pd.offsets.MonthEnd()` — but the research path was not switched, and because the test
carries the `integration`/`network` markers the gating suite deselects it, so nothing
has been red about it. Nothing was "fixed" here: the failure class was recorded first,
as the card requires. Follow-up: card `t_02050878` (pandas `ME` vs the 2.1.4 pin).

## What the duration decides

Measured execution is **3.4-4.7 min** for `tests/` alone, on a runner that also spends
26-29 s checking out 52,787 files and 25-29 s installing requirements. For comparison,
the per-push gating workflow has a recorded distribution over 12 runs
(`docs/ci_duration_history.json`): min 445 s, **median 645 s**, p90 708 s,
max 982 s, spread **2.21** — against `timeout-minutes: 30` (1800 s).

Two things follow, and one does not:

1. **The suite already runs on every push.** `ci-tests` executes four trees, gating, on
   every push to `main`, in 7.4-16.4 min. A *blocking full-suite job* is not a new
   capability — it would be a **second** full execution of the same tree per push,
   roughly doubling runner cost for a verdict that already exists. Rejected.
2. **Sharding buys nothing yet.** The worst recorded gating run is 982 s against an
   1800 s cap (1.8x headroom); the timing job's own worst is 344 s of job time. Shards
   would multiply the install/checkout overhead (55 s/run) and the pip-cache/pip
   variance without removing the tail. Rejected until a trigger below fires.
3. **The unfiltered tree has no owner.** The per-push gate deliberately deselects 87
   marker-selected tests and 69 quarantined ones — and that is exactly where both
   failures live. Nothing else executes them. That gap is worth a scheduled run.

### Decision: **nightly only** (not blocking, not sharded)

`full-suite-timing` keeps measuring the unfiltered tree and becomes **nightly**
(`cron: '38 9 * * *'`, was weekly `38 9 * * 1`) so the tests the gate deselects cannot
sit unmeasured for six days. It stays non-blocking by construction: no `push`/
`pull_request` trigger, `continue-on-error: true`, `::warning` on every non-zero
measurement code, and its own `concurrency.group` so a slow measurement can never
cancel or queue behind the guards. The minute is 38, not 0, because
`tools/gha_stagger_minute_zero.py --verify` rejects `:00` crons.

The contract test that pins this job
(`tests/test_full_suite_timing_workflow.py`) was updated with the cron: it now asserts a
**daily** recurrence (day-of-month, month and day-of-week wildcards) as well as the
minute-0 rule, so a silent regression to weekly fails a test instead of quietly
dropping coverage.

### Revisit triggers (whichever comes first)

- a timing run reports `timed_out: true` or hits the 1440 s budget → the tree no longer
  fits a single runner; shard by directory.
- `ci-tests` p90 exceeds 1200 s, or any run hits `timeout-minutes: 30` → shard the
  gating job, not the measurement.
- the unfiltered run reports a **new** exception class beyond the two above → that is
  new drift the per-push gate cannot see; triage it rather than widening the run.
- someone asks for a blocking full-suite gate: the answer is "`ci-tests` already is
  one, measured at median 645 s" — not a third job.

## Method and caveats

- Wall clock is measured by `tools/time_full_suite.py` around `subprocess`, not read
  from pytest's own clock (pytest's figure is published separately, verbatim).
- Install time is **outside** the timed window (25-29 s in these runs). The 198 s ->
  277 s swing between the two runs is therefore inside pytest execution, with only +19
  tests (+0.2 %) between them — so pip cache is *not* the explanation, and the series
  (not a single sample) is what a timeout should be sized from.
- `--tb=line` is the only deviation from the card's literal command; it changes
  traceback formatting, not selection or counts, and the argv is printed in every
  summary so the substitution is never implicit.
- No per-test timeout (`pytest-timeout` is not installed here, unlike `ci-tests`); a
  hung test is caught by the 1440 s budget, which reports `timed_out: true` and parses
  the partial log instead of losing the measurement.
- Local numbers are not CI's: 8,148 collected + 116 errors without the repo's deps.
