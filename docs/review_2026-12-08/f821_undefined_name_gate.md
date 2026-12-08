# Undefined names now fail CI (ruff F821, whole tree)

Date: 2026-12-08
Task: t_e0cbef40 (successor to t_a16ec512, the `bx_picks` fix)

## The class of bug, not the instance

`copy_trader_intel/main.py` used to run

```python
all_picks.extend(bx_picks)
```

with no `bx_picks` assignment anywhere. It compiled. It imported. It passed the
test suite. It raised `NameError` the first time the default scan path reached
the line. `t_a16ec512` deleted that one block, but nothing prevented the next
one: at the start of this task the tree held **197 live F821 findings across 65
files** (90 in `alpha_engine/`, including 32 `pd` uses in
`enhanced_strategies.py`, 22 in `scanner.py`, and the undefined `urllib`,
`logger`, `symbol`, `strategy` and leaderboard names in live scanners).

Neither existing gate can see this class:

* `py_compile` / ci.yml's compile step: the file parses, so it is green.
* the changed-files ruff step: it never looks at untouched files, and it only
  ran E9/F63/F7.
* pytest: it imports a fraction of ~6,200 tracked modules.

## What now gates it

* `tools/f821_gate.py` runs `ruff check --select F821` over every tracked `.py`
  file. It is used by both:
  * `.github/workflows/f821-gate.yml` on `pull_request` (pre-merge) and on push
    to main;
  * `.github/workflows/ci.yml`'s lint job (post-merge parity).
* `ruff.toml` now selects `F821` and excludes only the non-runnable reference
  fragments under `reports/continual_research/6gate_validation/pending_fresh_backtest/`
  (the same tree ci.yml's compile step already excludes; their own headers say
  they are "NOT meant to be run directly").
* `tools/f821_gate.py` skips git symlinks (mode 120000). A symlink's blob is a
  target path, not Python source; on a Windows checkout it otherwise looks like
  a syntax error.

Run it locally:

```bash
python3 tools/f821_gate.py --root .
```

Exit codes: `0` clean, `1` findings, `2` could not measure (git/ruff missing).
It refuses to report success when it cannot scan.

## The 197 findings

All 197 are resolved in the tree: the two live scanners were repaired (pandas
import, module logger, `urllib`, strategy-leaderboard import, symbol/strategy
scopes), the `np`/`htf_confirmation` fixes from the earlier branch are present,
and the remaining real defects were fixed (missing imports, undefined loop
variables, typo'd class names, dead `dir()`/`locals()` guards). Two files that
contained only the literal text `TEST` / `DOCSTART` were deleted:
`alpha_engine/momentum_crash_cot.py` and `alpha_engine/_test_write.py` (no
importers; the former was clobbered by a botched writer script).

No `# noqa: F821` was needed for the 73 sites named in the task.

## Scanner pitfall (do not replace the AST with a regex)

A naive binding scan of the shape `for Y in` **misses tuple unpacking**:

```python
for exchange, Y in pairs:   # Y is bound here too
    picks.extend(Y)
```

That is exactly the shape a retired-source block can take. The gate uses ruff,
which parses the file. `tests/test_copy_trader_retired_extend.py` pins this
difference: it asserts the AST scanner treats tuple-bound names as bound, and it
asserts the naive regex misses them, so the check cannot be "simplified" back
into a regex.

## Evidence

* `python3 tools/f821_gate.py --root .` -> `scanned 6193 tracked Python files
  (1 git symlink(s), 4 reference fragment(s) skipped)` / `OK -- no undefined names`.
* Negative control: a tracked probe file containing
  `picks.extend(bx_picks)` made the gate exit 1 with
  `F821 Undefined name \`bx_picks\``; removing it returned exit 0.
* `tests/test_copy_trader_retired_extend.py`: 5 passed.
