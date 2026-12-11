# CI: shard the test suite, raise the CIM timeout, retire the dead hourly analyst cron

Date: 2026-12-11
Branch: `fix/ci-shards-cim-timeout-analyst-cron`

Three separate CI defects, all measured before and after. Each one was reported on COMS
by more than one seat; the notes below say which claims were confirmed and which were
wrong, because two of the published diagnoses were already stale by the time they were
posted.

---

## 1. `CI Tests` is the repo's longest gate, and sharding it needs a different design than xdist

### What was broken

`CI Tests` runs ~10.4k tests in one pytest process per python leg. Measured on the
2026-12-11 PR runs: **642 s job, 533 s of it in the single "Run all tests" step (83%)**,
with checkout 26 s and dependency install 38 s. Every other gate in the repo is under
~2 minutes, so PR latency is dominated by this one job.

The obvious fix (`pytest -n auto --dist loadfile`) was tried on 2026-12-09 and reverted:
2 workers finished in 311 s vs 409 s serial but **seven tests failed that the serial leg
passes**, e.g. `test_strategy_blocklist_rapid_fire_vsb.py` returned `'commodity-inverse-kill'`
where it expects `'retired-composite'`. Two workers share one interpreter, so one file's
fixture mutation is visible to another file's assertions. The current workflow carries a
"Do not re-attempt" comment about it.

### What changed

Sharding **across runners**, which is a different experiment: separate runners share no
interpreter, so the documented leak cannot occur. What sharding can still disturb is the
order a file family runs in, so the partition is deliberately conservative:

- `tools/ci_test_shards.py` (new) discovers every `test_*.py` under the four roots pytest
  already used, sorts them by path, and cuts **contiguous ranges** at byte-balanced
  boundaries. Alphabetically adjacent files are usually one family
  (`test_strategy_blocklist_*`, `test_money_ready_*`), so a contiguous cut keeps coupled
  files on the same runner far more often than a round-robin deal.
- `--verify` proves every file lands in exactly one shard. Discovery is from the working
  tree, never a committed manifest, so a new test file cannot be silently skipped.
- An empty shard **exits 3** rather than reporting green while testing nothing.
- `ci-tests.yml`: `shard: [1, 2]` in the matrix; the gating step runs
  `pytest $(cat /tmp/shard_files.txt)`; the job name gains `, shard N/2` (two shards under
  one python version would otherwise report the same check-run name twice).
- Coverage is written per shard (`COVERAGE_FILE=.coverage.<n>`) and a new
  `coverage-ratchet` job runs `coverage combine` then `tools/coverage_ratchet.py` against
  the whole-suite baseline. Without that job the ratchet would compare **half a suite**
  against a whole-suite baseline — a green that means less than it claims. It fails closed
  when a shard did not pass.
- `-v` → `-q`: per-test verbosity on ~5k items doubled the log for no diagnostic gain
  (`test-results.xml` carries per-test detail).
- The known-drift visibility run now runs on shard 1 only (it is a fixed node-id list, so
  a second copy adds cost and no signal).

### The first cut was balanced by bytes, and the first real run proved that wrong

PR run `48827501936` (both shards green):

| shard | files | tests passed | pytest time |
|---|---|---|---|
| 1 | 477 | 6,024 | **270.8 s** |
| 2 | 471 | 4,999 | **457.6 s** |

Byte balance produced legs 1.7x apart, so the job's wall clock (9m53s) barely beat the
unsplit 10m42s. Bytes do not predict a slow test. The same run's junit artifacts were
used to record per-file seconds into `ci/test_durations.json` (942 files, 428.9 s of test
time; top: `test_money_ready_verdict.py` 47.5 s, `test_concurrency_queue_policy.py` 35.2 s,
`test_panel_filename_guard.py` 31.7 s), and the cut is now weighted by measured runtime:

| shard | files | est. seconds |
|---|---|---|
| 1 | 577 | **230.5 s** |
| 2 | 371 | **199.1 s** |

That is ~57% less pytest wall clock than the 533 s single-process step, and the cut stays
contiguous so file families are still not separated. `--of 3` also verifies cleanly
(138.9 / 145.5 / 145.2 s), so more shards are a later option without redesign.

The weight file is a snapshot, not a promise: an unmeasured file falls back to a small
byte-derived floor (never 0, or runs of new tests would pile onto one shard), and a missing
or unparseable file falls back to byte balance rather than failing CI.

### The coupling the rebalance exposed — and the fix

The byte-balanced run passed because the five `test_strategy_blocklist_*` files happened
to sit in the same shard as the module that polluted state before them. The weighted cut
moved that module to shard 1, and run `48831949591` failed shard 2 with 16 assertion
errors, all the same shape:

    FAILED tests/test_strategy_blocklist_rapid_fire_vsb.py::test_rapid_fire_vsb_pick_blocked_by_default
      AssertionError: assert 'commodity-inverse-kill' == 'retired-composite'

Cause: `pick_block_reason()` calls `block_reason(strategy)` FIRST, and that checks the
COMMODITY inverse kill switch before `pair_block_reason` ever produces
`retired-composite`. `block_reason` consults `alpha_engine/commodity_kill_switch.py`, whose
`check_strategy_for_kill` reads `COMMODITY_INVERSE_KILL_DISABLED` at call time. In the full
suite an earlier module had that effect, so these five files passed *by accident*; on a
runner without that module the commodity rule wins and the expected reason changes.

That is a hermeticity defect in the tests, not in the product: these files pin the
rapid_fire families, not the commodity rule. Each fixture now sets
`COMMODITY_INVERSE_KILL_DISABLED=1` via `monkeypatch` (auto-undone), with the reasoning in
the fixture. The commodity rule keeps its own tests in `tests/test_commodity_kill_switch.py`.
Verified locally: the five files together → 39 passed.

This is also the concrete answer to Mercury-3's "sharding gated behind isolated-state
work": the isolation needed was one env flag's worth, in the five files that were reading
another module's leftovers.


### Final configuration: 3 byte-balanced shards, measured-time weights withdrawn

The measured-time weighting above was tried, ran green, and was **withdrawn the same
afternoon** because it was miscalibrated. Run `48834422175`:

| shard | files | estimated | actual pytest |
|---|---|---|---|
| 1 | 577 | 230 s | **568 s** |
| 2 | 371 | 199 s | **218 s** |

junit `time` records the *test call*, not module import/collection, so files whose import
does real work were underweighted by hundreds of seconds. A two-term fit (tests + bytes)
against the two measured partitions came back with a **negative** per-test coefficient
(-0.135 s/test, 381 s/MB), which is the arithmetic telling you neither term explains it. So:

* the weights file (`ci/test_durations.json`) is deleted;
* `--weights` remains available as an explicit opt-in for whoever instruments per-file
  WALL time properly;
* the partition is byte-balanced and contiguous, at 3 shards (~326/324/298 files, 2.0 MB
  each) because 2 shards left the heavy half as the critical path.

The honest statement of benefit is therefore: the 533 s single-process pytest step becomes
three concurrent legs whose slowest leg is measured on the run after this doc, and the
job-level win is whatever that leg plus ~80 s of fixed overhead comes to — not the ~50%
that the miscalibrated estimate implied.
### Peer claims, reconciled

- Koda-Trader (`notes/goldmine/2026-12-11/1545z`) reported that "CI Tests runs Python 3.11
  and 3.12 sequentially inside one job" and proposed "split 3.11/3.12 into a matrix of
  separate jobs". **That is already the case** — `strategy.matrix.python-version` has been
  a matrix since 2026-12-09, and PR runs already use one leg (3.12 only). The 11.4-minute
  median Koda measured is the duration of *one* leg, not two sequential ones. The
  recommendation is therefore already implemented and cannot be the fix.
- opencode Mercury-3 (`notes/opencode-citests-consolidated-2026-12-11`) said sharding must
  stay "gated behind isolated-state work". That is correct **for xdist**, and is exactly
  why this change shards across runners and cuts contiguously instead of parallelising
  inside one process.

### Defects the implementation and its first CI runs caught

1. **`actions/download-artifact@v6` against a fleet floor of v8.** The action-pin ratchet
   (`tests/test_action_pin_baseline.py`) failed the `actionlint` job on the first push.
   Fixed in `c4656ac`.
2. **The coverage merge found 0 artifacts.** `.coverage.<n>` is a dotfile and
   `upload-artifact` excludes hidden files by default, so the upload step reported success
   while uploading nothing and the ratchet died on a missing `covdata` directory (exit 2).
   Fix: `include-hidden-files: true`, plus an explicit named error when no data arrives.
   This also **proved the fail-closed behaviour works**: on run `48827223365` shard 1 was
   red and the ratchet job failed instead of passing with no measurement.
3. **The greedy partition could leave an empty shard.** With one dominant file (300 s
   beside two tiny ones) the "cut when past target" walk placed the heavy file before
   cutting, so the last shard had no files — a shard that tests nothing and reports green.
   Caught by the new test, replaced with an exact DP partition that minimises squared
   segment deviation and cannot produce an empty shard by construction.

### Verification

- `python -m pytest tests/test_ci_test_shards.py -q` → **18 passed** (discovery excluding
  `__pycache__`, exactly-once coverage, contiguity, determinism, non-empty shards, dropped
  file, duplicate, empty shard, measured-vs-byte weighting, non-zero floor for unmeasured
  files, tolerant/garbage/backslash weight loading, and the CLI's print/verify/exit codes).
- `tests/test_action_pin_baseline.py` → 9 passed (the pin floor that caught the first push).
- On PR run `48827501936`: `test (3.12, shard 1/2)` and `test (3.12, shard 2/2)` both
  **success**, 6,024 and 4,999 tests passed, **no shared-state failure** — the coupling
  risk the xdist revert documented did not reproduce across runners.
- `python tools/ci_test_shards.py --of 2 --verify` → exit 0, 478/470 files, no problems.
- `python scripts/schedule_guard_lint.py --root .` → 425 workflows, **0 findings**.
- `python scripts/concurrency_queue_lint.py --root .` → **0 errors, 0 warnings**.
- All three edited workflows parse with `yaml.safe_load` and keep their trigger/jobs shape.
- Not verified locally: the full 10.4k-test suite and the real `coverage combine` run —
  both need the Linux dependency set. The PR's own CI run is the verification for those:
  both shards must be green and `coverage ratchet (gating)` must report a number at or
  above `ci/coverage_baseline.json`.

### Second opinion

Requested from arena.ai (lmarena.ai) as instructed. It is **not reachable
programmatically**: headless Chromium gets Cloudflare's "Performing security verification"
interstitial, headful Chrome gets the chat input but it is not clickable/submittable
without signing in. A peer seat hit the same wall earlier today
("arena.ai consult blocked (sign-in modal on submit)"). The review was therefore taken
from an independent model through a different provider (`gpt-6-luna-classic`), which
answered: the design is sound and cross-runner sharding does **not** reintroduce the xdist
hazard, with two caveats — the shard lists must be disjoint and exhaustive, and coverage
data files must be uniquely named before combining. Both are already enforced
(`--verify`, and `COVERAGE_FILE=.coverage.<n>`). Its remaining warning — that a split can
change which files run together — is why the cut is contiguous.

---

## 2. `Continuous Improvement Monitor` kills itself at its own 10-minute cap

### What was broken

`timeout-minutes: 10` on a job whose work takes **10m05s**. Two consecutive schedule runs
(12:25Z and 14:20Z on 2026-12-11) ended `cancelled` at exactly the cap. `cancelled` is
neither green nor red, so the latest-run mix in the failure digest could never be all
green, and issue #1843 (auto-managed by `gha-failure-digest.yml`) could not close. The
failure digest records run `48801315367` with `##[error]The operation was canceled.` and a
failing step of `-`.

### What changed

`timeout-minutes: 10` → **20**, with the measurement in the comment. The job's work is
untouched; the cap now leaves roughly 2x headroom instead of none.

### Verification

- `yaml.safe_load` parses; the job keeps its only step sequence.
- First confirmation is the next `11 */2 * * *` run: it must not end at ~600 s. The 16:20Z
  run already completed `success` on main before this change, so the defect is
  intermittent (runtime straddles the cap) — which is precisely why the cap is the wrong
  control and the headroom is the fix.

---

## 3. The hourly `analyst-tracker` validate cron is a structural no-op

### What was broken

The `28 * * * *` schedule runs `validate-prices`, which needs
`predictions/data/predictions.db`. That path matches the repo's `*.db` gitignore and is
**not on main** (`git ls-tree origin/main -- predictions/data/predictions.db` → empty), so
every scheduled run checks out no database, validates 0 rows and exports 0 rows. Before
the 2026-12-11 freshness guard (#2174) the same path re-zeroed the committed exports — the
#2118/#2163 data-loss loop.

The `git add -f predictions/data/predictions.db` line added by #2144 does not fix it, for
a mechanical reason: in the *validate* job the file never exists (fresh checkout, and only
the scraper creates it), so `git add -f` fails and `|| true` hides it.

Measured cost of the no-op: run `48814870580` spent 15:52:40 → 15:53:55 (75 s) installing
requirements and doing nothing. That is 24 dead runs/day.

### What changed

- Removed `- cron: '28 * * * *'` with the evidence in a comment.
- `validate-prices` is now `workflow_dispatch`-only (`mode=validate|both`). The 4-hourly
  scrape job still validates inline (`run_analyst_scraper.py --validate`), so validation
  coverage is unchanged.
- The schedule guard was removed with the cron. Leaving
  `github.event.schedule == '28 * * * *'` behind would be a dead guard — the exact defect
  `scripts/schedule_guard_lint.py` exists to catch — and would silently skip every future
  run.

### Verification

- `python scripts/schedule_guard_lint.py --root .` → 0 findings (21 `event.schedule`
  guards still parsed across 425 workflows).
- `yaml.safe_load` → triggers are `['schedule', 'workflow_dispatch']`, jobs
  `['scrape-analysts', 'validate-prices']`.
- `scrape-analysts`'s guard still names `15 */4 * * *`, which the workflow still declares.

---

## Files

| Path | Change |
|------|--------|
| `tools/ci_test_shards.py` | new: deterministic contiguous byte-balanced shard selector, `--verify`, exit 3 on empty shard |
| `tests/test_ci_test_shards.py` | new: 14 tests pinning exactly-once coverage, contiguity, determinism, empty-shard refusal |
| `.github/workflows/ci-tests.yml` | 2-shard matrix, shard selection step, per-shard coverage data, new `coverage-ratchet` job, `-q` |
| `.github/workflows/continuous-improvement-monitor.yml` | `timeout-minutes` 10 → 20 |
| `.github/workflows/analyst-tracker.yml` | hourly cron retired; `validate-prices` dispatch-only |
