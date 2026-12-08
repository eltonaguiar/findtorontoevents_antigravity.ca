# Copy-trader scan crashed on an undefined name every run (fixed 2026-12-08)

**Lane:** copy_trader_intel / CI honesty
**Card:** `t_a16ec512`

## Problem

`copy_trader_intel/main.py` carried a mutilated BingX block on the default scan
path (lines 490-494 at `origin/main` `0da20bc4`):

```python
if not okx_only and not hl_only:

    all_picks.extend(bx_picks)
```

`bx_picks` was assigned **zero times in the repository**, so every scan raised
`NameError: name 'bx_picks' is not defined` right after the Bybit block. Nothing
after line 492 ran: no Gate.io, no Binance, no DEX/GMX/Drift, no Forex, no
dedupe, no `active_picks.json` write.

Nothing caught it:

| gate | why it missed |
|---|---|
| compile gate | `py_compile` returns COMPILES OK — an undefined name is a runtime error |
| test suite | no test imported `copy_trader_intel/main.py` |
| workflow status | the step's exit code was discarded until `c11a67878c26`, which is why run 47997918529 shows the NameError and a successful step |

## Decision: delete, do not restore

BingX copy trading is already **retired**, not merely unimplemented:

- `copy_trader_intel/data/retired_sources.json` records `bingx` as retired
  2026-12-06: `POST /copy-trading/api/v1/trader/rank` -> 405, `GET` -> 404, and
  `BINGX_API_KEY` is not configured in CI, so the scraper wrote `[]` every hour.
- The scraper module that record names (`copy_trader_intel/bingx_scraper.py`) is
  gone from the tree, and `main.py` has no `run_bingx_scraper`, no `"BingX"`
  string and no `scraper_results["BingX"]` registration.

Restoring the block would have re-wired a dead source into the pipeline. The
block was deleted and replaced with a comment naming the retirement record, so
the next person re-adding BingX knows a live probe is the precondition.

## Change

1. `copy_trader_intel/main.py` — removed the bare block (the `if`, the blank
   line and the `extend`). No `bx_picks` identifier remains in the file.
2. `tests/test_copy_trader_main_stubbed_run.py` — new. Imports the module and
   runs `main()` with every `run_*_scraper` stubbed to `[]`, once per flag set
   (`default`, `--fast`, `--cex-only`, `--dex-only`, `--okx-only`, `--hl-only`,
   `--myfxbook-only`). `DATA_DIR` and the module `__file__` are re-anchored at
   `tmp_path`, and the two in-`main` imports (`cme_futures_bridge`,
   `olivierdanvel_wrapper`) are stubbed, so the test is hermetic and takes ~1 s.
3. `tests/test_repo_root_no_shell_artifact_files.py` — new guard. Fails when a
   root-level *file* name contains `$` or `=`, the residue of unquoted redirects
   (`> =2`, `> $.ci_run_id`). Root-level directories are ignored.
4. Deleted the four tracked root artifacts the guard covers: `$.ci_run_id`,
   `$.regime_label`, `=2`, `=3` (all zero-byte; `.gitignore` already ignores
   them with anchored `/\$.*` and `/=*`, but tracked copies survived and a
   whole-tree commit re-added them in `f5de70b6`).

## Verification (run locally, 2026-12-08)

- **The new test fails on the unmodified file** — proof it is not decorative:
  `pytest tests/test_copy_trader_main_stubbed_run.py::test_main_completes_with_all_scrapers_empty`
  -> `1 failed`, `NameError: name 'bx_picks' is not defined` at `main.py:492`,
  with the captured stdout stopping right after `Bybit: 0 picks`. Re-proved with
  the final test file by temporarily restoring the buggy lines.
- The root-artifact guard fails before the deletion with
  `['$.ci_run_id', '$.regime_label', '=2', '=3']`.
- After the fix: `9 passed in 1.44s` for both new files.
- `python -c "import copy_trader_intel.main"` -> exit 0.
- `py_compile` on `copy_trader_intel/main.py` -> OK.

## Why a test and not a runtime guard

`try/except NameError` around the line would have hidden a missing scraper and
kept the scan half-dead. The failure belongs in CI, at the point the module is
imported and run, not in a swallow at scan time.
