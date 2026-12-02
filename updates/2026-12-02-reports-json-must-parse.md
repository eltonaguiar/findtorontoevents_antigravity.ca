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

**2. Added `tests/test_reports_json_parseable.py`** - 5 tests:

| Test | Pins |
|---|---|
| `test_every_reports_json_file_parses` | every `reports/*.json` **file** parses; reports every failure with file, message, line, column |
| `test_parseable_artifact_inventory_is_pinned` | exactly **373** parseable artifacts, so a silently vanishing file fails |
| `test_quarantined_artifact_no_longer_matches_the_json_glob` | the bad file is out of the glob, still on disk, still >1 KB |
| `test_quarantine_still_holds_the_placeholder_that_justified_it` | the quarantine cannot outlive its reason |
| `test_a_directory_named_like_json_is_not_mistaken_for_an_artifact` | `is_file()` is deliberate, not accidental |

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
.............                                                            [100%]
13 passed in 0.39s
```

Measured before the quarantine: **374** `reports/*.json` files, **1** malformed.
After: **373** files, **0** malformed. `231` files in the repo resolve paths
under `reports/`, which is the blast radius the silent skip was hiding.

Six controls, each breaking one thing:

| Control | Injection | Result |
|---|---|---|
| positive | none | 4 pass |
| malformed file returns under `.json` | copy of the quarantined file | parse guard fires, names the file; glob guard fires too |
| file silently disappears | one artifact renamed `.json.hidden` | count pin fires (373 != 372) |
| quarantine deleted | `unlink()` | "is gone" fires |
| quarantine emptied | `write_text("")` | truncation guard fires on byte count |
| file repaired, quarantine kept | valid JSON written in | stale-quarantine guard fires, asks for un-quarantine |

All six fired; the positive case passes again after each restore.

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
