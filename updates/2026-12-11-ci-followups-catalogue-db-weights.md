# CI follow-ups: one workflow parse, a DB that actually stages, measured shard weights

Date: 2026-12-11
Follows: `updates/2026-12-11-ci-shards-cim-timeout-analyst-cron.md` (PR #2175)

Three defects that PR #2175's measurements pointed at. Each is small, each was
silent, and each had a wrong explanation attached to it before this change.

---

## 1. Four test modules parsed every workflow, independently

### What was broken

`tests/test_action_pin_baseline.py`, `test_concurrency_queue_policy.py`,
`test_workflow_git_pull_timeout.py` and `test_workflow_lint_gate.py` each globbed
`.github/workflows` and `yaml.safe_load`-ed every file (~425) themselves. A full
parse is ~1.0 s here, and `test_shared_literal_groups_raise_the_pending_ceiling`
called its loader **again inside its loop**, so one test paid a full parse per
shared concurrency group.

`functools.lru_cache` in #2176 fixed the loop case for one module only, and it is
process-global: the docstring has to tell future tests to call `cache_clear()`,
which is precisely the kind of shared state that keeps causing trouble here.

### What changed

* **NEW `tools/workflow_catalog.py`** — a `WorkflowCatalog` object: texts read at
  construction, YAML parsed once per instance, `documents()` / `document()`
  deep-copied out so a caller cannot mutate the cache, and `.fresh()` to re-read
  after a test writes a workflow file. Instance-scoped on purpose: no module
  global to clear.
* **`tests/conftest.py`** — one `session`-scoped `workflow_catalog` fixture.
* The four modules now take that fixture; `#2176`'s per-module `lru_cache` and its
  `functools` import are gone, because the catalogue supersedes them.
* **NEW `tests/test_workflow_catalog.py`** (8 tests) pins one-parse-per-instance,
  instance scope, the deep-copy guarantee, non-mapping files, and that the real
  directory loads.

### Verified

```
30 tests (the same four modules), one pytest process:
  before  6.74 s   slowest test 1.04 s
  after   2.40 s   slowest test 0.98 s (the first parse, paid once)
```

That is a 64% cut for these modules. In CI the saving is ~3 s per shard rather
than ~9 s, because the four modules were already sharing a process with the rest
of the suite; the point is that four parses became one.

One bug was caught by the new tests during development: `documents()` was first
written as `dict(self._documents)`, a shallow copy that still handed out the
cached nested dicts, so a caller could mutate the cache. `test_callers_cannot_
mutate_the_cached_view` failed, and the method now deep-copies.

---

## 2. `predictions/data/predictions.db` has never been committed

### What was broken, and the two wrong explanations

`git log -- predictions/data/predictions.db` on main is **empty**: not one commit,
ever. The commit step in `.github/workflows/analyst-tracker.yml` says:

```sh
git add -f predictions/data/predictions.db predictions/data/predictions.db-journal 2>/dev/null || true
```

I first blamed `.gitignore`. That was wrong: line 59 `*.db` is negated at line 69
`!predictions/data/predictions.db` (and then re-ignored by line 279 `**/*.db`,
which is what `git check-ignore -v` reports). But ignore status never mattered,
because:

1. `predictions/db.py` sets `PRAGMA journal_mode=WAL`. The sidecars are `.db-wal`
   and `.db-shm`; **a `.db-journal` never exists** for this database.
2. git aborts the **entire** `git add` when any one pathspec is missing. Verified
   in a scratch repo:

```
$ git add -f a.db a.db-journal
fatal: pathspec 'a.db-journal' did not match any files
exit=128   staged=[]
```

`|| true` hid the 128. So the DB was never staged, in either job, since the line
was written.

### What changed

Both jobs (scrape and validate) now:

* checkpoint the WAL into the main file with `PRAGMA wal_checkpoint(TRUNCATE)`,
  so committing only `predictions.db` is complete and the transient `-wal`/`-shm`
  files stay out of git;
* `git add -f --` only paths that exist (`if [ -f ... ]`);
* verify the result against the index
  (`git diff --cached --name-only | grep -qx ...`) and `exit 1` if `git add`
  returned 0 but nothing was staged;
* **fail** the scrape job when the DB is missing (it just exported JSON from it),
  **warn** in the dispatch-only validate job.

**NEW `tests/test_analyst_tracker_db_persist.py`** (5 tests) reads the workflow
text and pins each of those properties, including that the executable lines never
name a `.db-journal` again and never swallow the add.

A heredoc checkpoint was written first and made the YAML unparseable: a block
scalar ends at the first column-0 line, and a shell heredoc terminator must be at
column 0. The YAML parse check caught it before any push; the checkpoint is a
`python3 -c` one-liner now, and both cases have a comment explaining why.

---

## 3. Shard weights from measured per-file wall time

### What was broken

`tools/ci_test_shards.py` balanced shards by **file size**, producing legs of
390 / 310 / 231 s (run 48837285232). Two cheaper signals were tried and both
failed, measured:

* per-file junit `time`: predicted 230 s vs 199 s, next run took **568 s vs
  218 s**. junit `time` is the test *call*; it excludes interpreter start, plugin
  load, module import and collection.
* `time = a*tests + b*bytes`, fitted from the two measured partitions: per-test
  coefficient **-0.135 s/test** (negative), i.e. not a model of the system.

### What changed

* **NEW `tools/measure_test_costs.py`** — one subprocess per test file, timed end
  to end, with the same pytest flags the gating step uses (`--no-cov`,
  `-p no:cacheprovider`). Supports `--shard i/of n` for the CI matrix (strided, so
  one alphabetically-adjacent slow family cannot dominate a measuring runner) and
  `--merge` for the final assembly. Failed files are recorded in `failed` rather
  than silently averaged in.
* **NEW `.github/workflows/measure-test-costs.yml`** — `workflow_dispatch` only,
  matrix of 4, merge job proves the new weights balance three shards
  (`--verify --weights`) and commits `ci/test_wall_weights.json` with `[skip ci]`.
* **`.github/workflows/ci-tests.yml`** — the select step uses
  `--weights ci/test_wall_weights.json` when the file exists and warns (rather
  than failing) when it does not, so a missing snapshot cannot turn into red CI.
* **NEW `tests/test_measure_test_costs.py`** (5 tests) pins the merge arithmetic
  (max of two measurements, union of failures) and the pytest invocation.

### Measured result

See the "Weights" section at the bottom of this doc for the numbers from the run
that produced `ci/test_wall_weights.json`; the shard split and the CI legs are
recorded there too, after the first CI run on the new weights.

Local measurement caveat, stated because it changes what a file measures: this
workstation has two pytest plugins that both define `--browser`, so any run with
plugin autoload on dies with an INTERNALERROR. Local measurement therefore sets
`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, which the tool records in `_meta`
(`plugin_autoload: false`). CI installs only `pytest`, `pytest-cov` and
`pytest-timeout` and does not have that conflict, so the authoritative weights
should come from the dispatch workflow, not from this workstation.

---

## Files

| Path | Change |
|---|---|
| `tools/workflow_catalog.py` | new: one parse per process, instance-scoped |
| `tests/conftest.py` | `workflow_catalog` session fixture |
| `tests/test_action_pin_baseline.py` | uses the fixture, no own glob |
| `tests/test_concurrency_queue_policy.py` | uses the fixture, loop re-parse and `lru_cache` gone |
| `tests/test_workflow_git_pull_timeout.py` | uses the fixture |
| `tests/test_workflow_lint_gate.py` | uses the fixture |
| `tests/test_workflow_catalog.py` | new: 8 tests |
| `tools/measure_test_costs.py` | new: per-file wall time, shard + merge modes |
| `.github/workflows/measure-test-costs.yml` | new: dispatch-only matrix |
| `.github/workflows/ci-tests.yml` | weights when available, honest fallback |
| `.github/workflows/analyst-tracker.yml` | WAL checkpoint + verified staging, both jobs |
| `tests/test_analyst_tracker_db_persist.py` | new: 5 tests |
| `tests/test_measure_test_costs.py` | new: 5 tests |

## Verification

* `pytest tests/test_workflow_catalog.py tests/test_action_pin_baseline.py
  tests/test_concurrency_queue_policy.py tests/test_workflow_git_pull_timeout.py
  tests/test_workflow_lint_gate.py` — 38 passed.
* `pytest tests/test_analyst_tracker_db_persist.py tests/test_measure_test_costs.py`
  — 10 passed.
* YAML parse check on all three edited/new workflows — all parse; both edited ones
  still expose the same job lists (`scrape-analysts`, `validate-prices`) and
  (`test`, `coverage-ratchet`).
* The root-cause claim for the DB is a reproduction, not an inference: the scratch
  repo shows exit 128 and an empty index.

## Not done here

* The retired hourly cron is **not** re-enabled. Re-adding it is a separate change
  and should wait until a scheduled scrape run has produced a committed DB — the
  point of fix 2 is to make that observable first.
* `ci/test_wall_weights.json` still needs one dispatch run on CI to be
  authoritative (see the local-plugin caveat above).

---

## Follow-up (same day): the measured weights were silently ignored

The first dispatch run produced `ci/test_wall_weights.json` (951 files, 14 that
failed in isolation, 1089.9 s total) and committed it to main. Then:

```
python tools/ci_test_shards.py --of 3 --verify --weights ci/test_wall_weights.json
shard 1/3: 326 files, 2009604 bytes, ~1.0s
```

`~1.0s` is a byte-scaled number, not a measured one. The weights file nests its
map under `"files"` (so `_meta` can carry provenance); `load_weights` understood
only the flat form, so it returned `{}` and the split fell back to bytes. The
`--verify` step passed, because it checks coverage, not whether the weights were
used — the same "silent fallback" shape as the DB bug in section 2.

Fixed:

* `load_weights` accepts both shapes (flat, and `{"files": {...}}`).
* NEW `--require-weights`: exits 2 when `--weights` yielded no usable entries,
  with `::error title=ci-shards::`. Without it, the fallback now emits a
  `::warning` instead of nothing.
* `measure-test-costs.yml` passes `--require-weights`, so a future format drift
  fails the measuring job rather than committing a file that changes nothing.
* 5 tests added (`tests/test_ci_test_shards.py`): both shapes, the fail-closed
  flag, the warning path, and `--require-weights` without `--weights`.

Result with the real weights:

```
shard 1/3: 331 files, ~362.53s
shard 2/3: 278 files, ~362.77s
shard 3/3: 342 files, ~364.62s
```

0.6% predicted spread, against the byte split that actually measured
390 / 310 / 231 s. Note the weights are per-file process times, so a leg's real
time adds pytest startup once plus the suite-wide fixed overhead (~80 s) that no
partition can divide; the prediction is a balance check, not a promise. The
measured legs from the next CI run are the number that counts.

---

## Follow-up 2: the weights charged per-file startup to every file

The first weighted CI run (PR #2181, run 48850677907) measured legs
**336 / 183 / 238 s** against a prediction of 363 / 363 / 364. Critical path was
better than the byte split's 390 s, but the spread was now 1.8x the wrong way.

Cause, and it is arithmetic rather than mystery: a shard runs **one** pytest
process, so interpreter start, plugin load, conftest import and pytest's own
collection cost are paid once per leg. The measurement ran one process *per
file*, so those ~0.4 s were included 300+ times. A file with three trivial tests
weighed ~0.5 s when its marginal cost inside a shard is ~0.05 s.

Fixed:

* `measure_startup()` times a pytest run over a single trivial test and records
  it in `_meta.startup_s`;
* `adjust_for_startup()` subtracts it per file, floored at 0
  (`tests/test_measure_test_costs.py::test_startup_is_subtracted_and_floored_at_zero`);
* weights are regenerated by re-dispatching `measure-test-costs.yml`, which now
  proves the split with `--require-weights`.

The honest summary of this whole thread: two "improved" partitions were wrong
before one was right, and each was caught by measuring the *next* run rather than
by reasoning about the current one. Byte balance remains the fallback whenever
the weights file is missing or unusable.

---

## Measured result (single runs, CI, 3.12 leg)

| partition | legs | critical path |
|---|---|---|
| byte balance (run 48837285232) | 390 / 310 / 231 s | 390 s |
| weighted v1, no startup correction (48850677907) | 336 / 183 / 238 s | 336 s |
| weighted v2, startup-corrected (48856164131) | **202 / 178 / 235 s** | **235 s** |

The startup-corrected split is **40% off the critical path** (390 → 235 s), and all
seven jobs in that run — six shard legs plus the gating coverage ratchet — were green.

Two honest caveats, both visible in the same run:

* The prediction was 324.8 / 324.9 / 325.0 and the legs came back 202 / 178 / 235.
  A single heavy file (tests/test_money_ready_verdict.py alone measured 103.8 s) and
  per-file variance dominate at this size; the partition is better than bytes but it is
  not even.
* The 3.11 legs of the *same* run, over the *same* file lists, ran 193 / 101 / 151 s.
  Identical assignment, same commit, same runner pool, up to 77 s apart per leg. So
  treat a single run's legs as indicative, not as a stable benchmark; the durable claim
  is that the critical path is shorter across runs, not the exact seconds.

`_meta` in the weights file keeps each measuring runner's `startup_s`, so the numbers
can be re-derived without re-running anything.

---

## Follow-up 3: main-only coverage failure — the two interpreters collided

Issue #2182 (gha-failure-digest) flagged `coverage ratchet (gating)` red on main
@ `05f4626a4`, run 48847948127, with:

```
sqlite3.DatabaseError: database disk image is malformed
coverage ratchet: cannot measure — coverage-combined.xml not found
```

Cause: every matrix leg wrote `.coverage.${{ matrix.shard }}`, so the 3.11 and 3.12
artifacts contained the **same filename**; `merge-multiple: true` put both in one
directory, one clobbered the other, and `coverage combine` read the result as a
corrupt SQLite database.

This is the asymmetry that made it invisible on pull requests: PRs run a single
interpreter (`3.12`), so three files with distinct names combine fine. Only `main`,
which runs six legs, can produce the collision.

Fixed:

* `COVERAGE_FILE: .coverage.<shard>.<python-version>` — distinct names per leg;
* the ratchet downloads `coverage-data-py3.12-*` only: the gating interpreter is
  3.12, and its three shards cover the suite exactly once. Combining coverage
  databases written by different interpreters is the thing that broke;
* **NEW `tests/test_ci_coverage_isolation.py`** (3 tests) pins both properties and
  the six-leg matrix, so the guard lives somewhere a PR run can actually execute it.

The fail-closed behaviour is what kept this honest: the ratchet refused to report a
coverage number it could not measure, instead of reporting a partial one as if it
were the whole suite.


## Follow-up 5: the DB guard's false positive (2026-12-11, evening)

### What broke

The DB is now actually on main — commit `f61e9d37cfa`, `predictions/data/predictions.db`,
61,440 bytes, from the 20:34Z scheduled scrape. First time in the repo's history.

That exposed a defect in the guard I had written an hour earlier. `git add -f` on a file whose
bytes already match `HEAD` stages nothing and exits 0. My check read "nothing staged" as
"staging did not take" and failed the job:

    run 48871455708 (workflow_dispatch, mode=validate)
      Run price validation        Validated 10: 0 closed, 10 active     <- real work, 10 rows
      Commit results              ::[error]git add returned 0 but the DB is NOT staged

The validation was fine; the commit guard was wrong. A no-op is the *normal* outcome of a
validate pass with no price movement — and the same false positive would fail the 4-hourly
`15 */4` scrape on any run that changed no DB bytes, which used to be masked because the DB
was never committed at all.

### What changed

Both staging blocks (scrape-analysts, validate-prices) now distinguish three cases:

| state | branch | outcome |
|---|---|---|
| modified, staged | `git diff --cached` matches | logs bytes staged |
| unchanged since HEAD | `git cat-file -e HEAD:predictions/data/predictions.db` | logs "unchanged since HEAD; nothing to persist", continues |
| untracked and not staged | neither | `::error ... neither staged nor in HEAD`, exit 1 |

The third row keeps the original defect caught: an ignored DB that git refused to stage still
fails loudly, which is what `|| true` used to hide.

`tests/test_analyst_tracker_db_persist.py` gained `test_an_unchanged_db_is_not_a_failure`
(6 tests total, all pass locally): both jobs need the HEAD branch, the old message must be gone,
and the "neither staged nor in HEAD" error must survive.

### Verified

- 6/6 in `tests/test_analyst_tracker_db_persist.py`.
- `yaml.safe_load` parses the workflow; jobs are `scrape-analysts`, `validate-prices`.
- A dispatched `mode=validate` run on this branch confirms the no-op path end to end.

### Consequence for the retired hourly cron

The original reason for retiring `28 * * * *` — "the DB is not on main, so validate checks 0
rows" — is no longer true: this run validated 10 rows. The remaining blocker was this guard,
not the cron's usefulness. Re-enabling `28 * * * *` is therefore a one-line change that is now
safe *after* this fix lands, but it is not made here: a validate pass has run exactly once, and
one supervised run is thin evidence for turning on 24 runs/day.
