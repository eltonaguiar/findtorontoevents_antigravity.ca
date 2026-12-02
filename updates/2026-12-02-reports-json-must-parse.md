# `reports/*.json` now has to actually be JSON

**Date:** 2026-12-02
**Surface:** `reports/quant_top_notch_ui_data_2026-06-06.json` (quarantined) +
new `tests/test_reports_json_parseable.py`
**Context:** found while building the guard in PR #1289, whose `_iter_json` helper
was silently skipping this file

## What was broken

`reports/quant_top_notch_ui_data_2026-06-06.json` could not be parsed. Line 32:

```json
    "EQUITY": { ... similar structure abbreviated in real but full in writeup },
    "FOREX": { ... },
    "COMMODITY": { ... },
```

That is prose where a JSON value belongs. Parsing stops there.

It was not a truncated write. The file's own `summary.classes_covered` lists ten
asset classes, and **three of them - EQUITY, FOREX, COMMODITY - were never
written down at all.** Each is a literal `{ ... }`. The remainder also carried
`"n": "~100 lab"` and `"WR": "lab~"` - strings in numeric fields, which would
break any arithmetic a consumer attempted.

The companion research report explains how this happened.
`reports/deep_dive_all_asset_classes_quant_top_notch_2026-06-06.md` says of its
own data source:

```
See /tmp/quant_top_notch_data.json (full structured) and excerpt in final response.
(End report. Full per-class expanded in /tmp/quant_top_notch_data.json template;
copy/edit for updates/ if needed.)
```

The real artifact was written to `/tmp`, which does not persist. What got
committed under `reports/` was a summarised rewrite of a temp file. The missing
per-class sections were never anywhere durable, so no later diligence could have
recovered them from this path.

## Why this needed a test, not just a cleanup

231 files in this repo resolve paths under `reports/`, and the common idiom is:

```python
for path in REPORTS.glob("*.json"):
    try:
        doc = json.loads(path.read_text())
    except json.JSONDecodeError:
        continue          # silent
```

Skipping is the right behaviour - one bad file should not kill a scan - but it is
**silent**, so a directory containing a fake artifact and a directory that is
entirely real produce identical output. That is the same defect as the
`*_same_window` guard fixed in #1288/#1289, one layer down: the scan looked
healthy because nothing counted what it skipped.

Deleting the one bad file would have fixed today and left the class of failure
in place. So the fix is both.

## What changed

**1. Quarantined the artifact** (content preserved, not deleted):

```
reports/quant_top_notch_ui_data_2026-06-06.json  ->  .json.txt
```

A `.json` suffix is a promise the file parses. This one cannot, and it is
unreferenced by any code - the only mentions are prose in two `.md` files. The
`.json.txt` name keeps the CRYPTO / ETF / FUTURES / BOND figures (which are
sourced and plausible) on disk while removing the file from every `*.json` glob.

**2. Added `tests/test_reports_json_parseable.py`** - 7 tests:

| Test | Pins |
|---|---|
| `test_every_reports_json_file_parses` | every committed `reports/*.json` **file** parses; reports every failure with file, message, line, column |
| `test_parseable_artifact_inventory_is_pinned` | exactly **373** committed artifacts, so a silently vanishing file fails |
| `test_quarantined_artifact_no_longer_matches_the_json_glob` | the bad file is out of the glob, still on disk, still >1 KB |
| `test_quarantine_still_holds_the_placeholder_that_justified_it` | the quarantine cannot outlive its reason |
| `test_a_directory_named_like_json_is_not_mistaken_for_an_artifact` | `is_file()` is deliberate, not accidental |
| `test_the_other_reports_scan_has_nothing_left_to_skip` | the sibling guard's silent `continue` swallows nothing |
| `test_no_untracked_json_has_been_written_into_reports` | no test writes scratch `.json` into `reports/` |

The inventory is derived from `git ls-files -- ':(glob)reports/*.json'`, not
from a directory walk. Two reasons, both learned the hard way:

- **A walk is order-dependent.** The first version of this guard pinned 373
  against `REPORTS.glob("*.json")` and was **red in CI** at "374 files present,
  pinned 373" while a clean checkout of the identical commit measured 373. An
  exact count over a directory that other tests can write into only holds if
  the walk sees a fixed set, and it does not.
- **`:(glob)` is load-bearing.** A plain git pathspec `reports/*.json` matches
  recursively (git's `*` crosses `/`) and returns ~3,900 nested artifacts
  instead of the 373 top-level ones the Python glob describes. `:(glob)` turns
  on `FNM_PATHNAME` so the two walks agree about scope.

The pin counts **committed** artifacts precisely because that is the thing
worth pinning: a committed-but-broken artifact is a shipped defect, a test's
scratch file is not. `test_no_untracked_json_has_been_written_into_reports`
keeps that narrowing from hiding anything - if a test does write into
`reports/`, it is named there rather than absorbed into a count mismatch.

The last test is the one that closes the loop rather than the symptom. The
`*_same_window` guard walks the same directory with its own `except
(JSONDecodeError, UnicodeDecodeError, OSError): continue`. That `continue` is
correct - one bad file must not kill a scan - but it is silent, so its coverage
shrinks whenever a file stops parsing and nothing says so. Rather than duplicate
the skip logic in a second place and let the two drift apart, this test loads
the sibling module and compares what it actually parsed against `_json_files()`.
The difference is, by construction, exactly the set of files being swallowed.
Both guards now agree about what is readable, and the agreement is asserted.

The count pin is an **exact** number, not a floor. `>= 373` would pass while
files went missing - the opposite of the point.

Two details worth calling out:

- **`is_file()` is load-bearing.** `reports/intrabar_replay_mega_mutation_20260605.json`
  is a *directory*. A naive `read_text()` on it raises `IsADirectoryError`, which
  `except json.JSONDecodeError` does **not** catch, so that one oddly-named
  directory would kill an otherwise-correct scan. The last test documents this.
- **The quarantine is self-revoking.** If someone completes the file,
  `test_quarantine_still_holds_the_placeholder_that_justified_it` fails and tells
  them to rename it back and delete the quarantine tests - rather than leaving a
  stale exclusion that nobody dares remove.

The parse-failure message deliberately does **not** offer a skip list. The point
is that the set of readable artifacts is known, not that unreadable ones are
tolerated.

## Verification

Both guards together, in a real worktree (`/tmp/wt-badjson`):

```
$ .venv/bin/python -m pytest tests/test_reports_json_parseable.py tests/test_same_window_labels.py -q
...............                                                          [100%]
15 passed in 0.49s
```

The four measurements the pin depends on all agree:

```
committed: 373      # git ls-files -- ':(glob)reports/*.json'
inventory: 373      # what test 1 actually parses
on-disk  : 373      # REPORTS.glob("*.json"), files only
untracked: []       # nothing scratch sitting there
pin      : 373
```

After: **373** committed artifacts, **0** malformed. `231` files in the repo
resolve paths under `reports/`, which is the blast radius the silent skip was
hiding.

Seven controls, each breaking one thing:

| Control | Injection | Result |
|---|---|---|
| positive | none | 7 pass |
| malformed file returns under `.json` | copy of the quarantined file | parse guard fires, names the file; glob guard fires too |
| committed file vanishes from the tree | `pick_flow_snapshot.json` renamed `.json.hidden` | parse guard fires by name: `pick_flow_snapshot.json: committed but missing from the working tree` |
| quarantine deleted | `unlink()` | "is gone" fires |
| quarantine emptied | `write_text("")` | truncation guard fires on byte count |
| file repaired, quarantine kept | valid JSON written in | stale-quarantine guard fires, asks for un-quarantine |
| scratch file dropped in `reports/` | `write_text('{}')` to a new name | names it: `exist on disk but are not committed: ['zz_scratch_probe.json']` |

All seven fired; the positive case passes again after each restore.

One of those rows changed meaning when the pin moved to the committed
inventory. While the pin was a directory walk, hiding a committed artifact
tripped the *count* (`373 != 372`). Now the count is derived from
`git ls-files`, so it stays 373 - git still knows the file is committed - and
the missing file is caught instead by test 1, which reports it **by name**
alongside the parse failures. That is a strictly better failure: `373 != 372`
tells you a number changed, `pick_flow_snapshot.json: committed but missing from
the working tree` tells you which file and what happened to it. The count pin's
remaining job is to catch a genuine add/remove *in the commit*, which is exactly
the event that should require re-measuring it.

### The first version of this guard was red in CI, and why

The pin shipped first as a count over `REPORTS.glob("*.json")`. CI rejected it:

```
374 reports/*.json files present, pinned 373
```

A clean checkout of the *identical commit* measured 373, so the extra file was
not in the commit - it was created during the run. Two causes, both real:

- **`tests/test_forex_carry.py`** called `run_carry_backtest(output_path=None)`
  three times. `None` is the tool's documented "write it for me" sentinel, which
  resolves to `<repo>/reports/forex_carry_backtest_<YYYYMMDD>.json`
  (`tools/research/forex_carry.py:347-354`). The filename carries the date, so
  the file is new and untracked every day the suite runs.
- **`tests/test_purge_zero_pnl_picks.py`** ran
  `tools/purge_zero_pnl_picks.py`, which wrote
  `reports/purge_zero_pnl_report.json` relative to the process CWD.

Both are fixed here rather than papered over: the purge tool grew an `--out-dir`
flag (default `reports`, so operator usage is unchanged) and every test
invocation now passes `tmp_path`; the carry tests pass an explicit
`output_path` under `tmp_path`. `git status --porcelain reports/` is empty after
the suite.

That fixes the two writers that were known. It does **not** make the pin safe,
because the next test that writes into `reports/` would break it in exactly the
same way - which is why the pin is now over the *committed* inventory
(`git ls-files`), and why the seventh test names any untracked file instead of
letting it surface as an off-by-one in a count.

`:(glob)` in that pathspec is load-bearing. A plain `reports/*.json` matches
**recursively** (git's `*` crosses `/`) and returns ~3,900 nested artifacts
instead of the 373 top-level ones, so the two walks would silently disagree
about scope.

The broad control for this was running every test module that mentions
`reports` - **79 modules**, `1439 passed, 18 skipped, 1 xfailed, 2 failed` in
89.6s. The two failures are pre-existing
(`tests/test_kimi_promotion_unblock.py`, unrelated to this guard). That run also
revealed four *tracked* files being appended to by tests
(`reports/etf_vix_gate_log.jsonl`, `reports/vix_gate_shadow_log.jsonl`,
`reports/multi_asset_cot_db_verify.json`,
`reports/supplemental_prework_audit_2026_05_14_test.json`) plus
`alpha_engine/data/recent_exits.json` and `audit_dashboard/data/pcg5_log.json`.
Those mutations do not change the file count, so they cannot move the pin, and
they were reverted rather than folded into this change - they are a separate
"tests mutate tracked committed artifacts" defect, recorded here so the next
person does not have to rediscover it from a dirty tree.

## What this does NOT do

- **Does not delete the quarantined research.** The CRYPTO/ETF/FUTURES/BOND
  numbers are still readable at `.json.txt`. Deleting it is a decision someone
  can make on purpose; losing it must not happen by accident.
- **Does not reconstruct the missing EQUITY/FOREX/COMMODITY sections.** Their
  source was a `/tmp` file that no longer exists. Rebuilding them means re-running
  the analysis, not repairing this file.
- **Does not change any consumer.** The file was referenced by no code, so no
  tool loses an input. Any tool that *was* silently skipping it now has one fewer
  file in its glob - correct behaviour either way.
- **Does not audit `.json` files outside `reports/`.** Scoped deliberately; the
  231-file blast radius is what made `reports/` the priority.
