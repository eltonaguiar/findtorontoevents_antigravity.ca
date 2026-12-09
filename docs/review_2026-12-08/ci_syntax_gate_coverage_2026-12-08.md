# CI Python syntax gate: 41.2% -> every tracked file (2026-12-08)

Issue #1551 (comment 7507061084) / task t_b96d9c3f.

## Before

`ci.yml` job `lint`, step `Lint — Python compiles`:

```yaml
run: python3 -m compileall -q tools alpha_engine audit_trail
```

Run `47993334670` (green, 2026-12-08 05:19Z) therefore proved only that 2,540 of
6,167 tracked `.py` files parse: 41.2%. Nothing parsed `incubator/` (690),
the 419 scripts at the repo root, `baby_strategies/` (230), `scripts/` (114)
or the `ml_*` packages. `tests/` (807) is not collected by
`verification-tests.yml` either - that workflow runs an explicit 10-file
pytest list.

## After

The file list is computed from git (`git ls-files -s -- '*.py'`), so a new
directory is covered the moment it is tracked. Files are compiled in memory
(`compile()`) instead of with `compileall` so the checkout stays clean; the
parse is identical. The step prints and summarises the counts.

First run on the new gate (`47996704941`, main `56b2509`, green):

```
tracked .py files: 6168
compiled: 6163/6163  (excluded 4, git symlinks 1)
directories covered: 113 (largest: tools 1461, alpha_engine 991, tests 806, incubator 690, <repo root> 419)
```

### Exclusions (in the workflow, each with its reason)

| excluded | why |
|---|---|
| `reports/continual_research/6gate_validation/pending_fresh_backtest/` (4 files) | reference fragments, not modules: their own headers say they show "relevant sections only" of a patch and are "NOT meant to be run directly" |
| git symlinks (mode `120000`, 1 file: `tests/test_gha_dead_gate_scan.py`) | the blob is a target path, not source |

## What widening it found

12 files had never been parsed by any workflow. All repaired in `d5d71366`,
none excluded:

* `genome/mutation_lab/mega_equity_strategies.py`, `.../mega_forex_strategies.py` - stray `]` in four comparisons
* `quantum_fusion_core_test.py`, `quantum_fusion_quick_test.py`, `model_health_integration.py` - a real newline left inside a string literal, splitting three `print(` calls
* `discord_status.py` - a block copy-pasted at column 0 inside `send_discord_status()`, leaving a module-level `return` (`discord_status.yml` runs this file)
* `scripts/eliminate_stale_low_beta.py` - the whole file was HTML-escaped (`&#10;`, `&#39;`)
* `test_data_validator.py` - tool-call junk (`</content>`, `<parameter name="filePath">...`) appended after `asyncio.run(main())`
* `generate_review.py` - trailing markdown docstring never closed
* `research/subagents/btcusdt_edge_investigation.py` - one list element missing its opening quote
* `genome/import_to_ejaguiar1.py`, `live-monitor/cfl_odds_scraper.py` - f-strings that only Python 3.12+ accepts (PEP 701 same-quote nesting). CI runs 3.11, so these were syntax errors for the interpreter that runs the gates. Found by run `47995693389`, not by the local 3.12 check.
* one 1704-byte file named with box-drawing characters containing an ASCII table, deleted.

## Evidence that the gate goes red

* `47996274684` - branch `ci/python-syntax-coverage` with a planted
  `incubator/_ci_syntax_probe.py` (`def broken(:`): `lint` failed,
  `SYNTAX ERROR incubator/_ci_syntax_probe.py: SyntaxError: invalid syntax (line 2)`,
  compiled 6163/6164. Probe removed in the next commit (`c3b0c8f6`), which ran
  green as `47996491233`.
* `47995693389` - red on the two 3.12-only f-strings, i.e. the gate reports
  what the 3.11 interpreter really rejects.

## Run summary

Each lint gate now appends its own count to `$GITHUB_STEP_SUMMARY`, and a
closing step states that this workflow runs no tests:

```
- **JavaScript parsed:** 163 files, 0 unexpected parse failure(s)
- **Python compiled:** 6163/6163 tracked .py files, 0 syntax error(s) (4 excluded, 1 git symlink) - 113 directories
- **Workflow YAML validated:** 416 workflows, 0 invalid
- **Python style (ruff E9,F63,F7):** ran on N changed .py file(s) (base=<sha>)
```

The style gate also emits `::notice` when it skips, so a data-only push cannot
read as "style was checked".

## Also fixed while in there

`base="$(git rev-parse HEAD~1 2>/dev/null || git rev-parse HEAD)"`: on the
depth-1 checkout `git rev-parse HEAD~1` prints `HEAD~1` on stdout before
failing, so the base became a two-line string, `git diff` failed, and the
ruff gate silently reported "no Python files changed" on every
`workflow_dispatch` run. `--verify --quiet` fixes it (`06a8425c`).

## Boundaries

* `ci.yml` still runs no tests (jobs: `lint`, `build`). Test passage is
  `verification-tests.yml`'s job and was not merged in here.
* This is a syntax gate, not an import/dependency gate: an unparsable file
  fails, an importable-with-missing-deps file does not.
