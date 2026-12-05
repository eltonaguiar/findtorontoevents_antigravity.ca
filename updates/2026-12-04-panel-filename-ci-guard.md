# CI guard: no tool may build a sanitised panel filename

Date: 2026-12-04. PAPER ONLY (a lint gate, no research result).

## What was broken

`data/cache/hub_scan/` holds two spellings of the same instrument:

    EURUSD=X_1d.csv   5,971 rows  2003-12-01..   <- the data cron writes this
    EURUSD_X_1d.csv   1,300 rows  2021-12-06..   <- tools that sanitised "=" to "_"

Any code doing `"%s_1d.csv" % sym.replace("=", "_")` read the short file, which
removed FOREX's in-sample period entirely and made every FX measurement
2021-onward without saying so (see `updates/2026-12-04-fx-long-history-is-oos.md`).
The loader fix repaired the call sites; nothing stopped the next one from
appearing.

## What was added

**`tools/check_panel_filename_resolution.py`** — stdlib-only checker. A line is a
violation when it builds a `*_1d.csv` path **in code** and a `replace("=", "_")`
appears within four lines of it.

Precision matters here, because the fix's own comments and docstrings quote the
banned pattern, and a gate that fires on documentation gets switched off within a
week:

- trailing comments are stripped (quote-aware, so `"#"` inside a string survives);
- module/class/function **docstrings are blanked** with `ast`, so prose about the
  bug is not a violation;
- the filename must appear in code on the reported line, so the marker and the
  sanitising call can be on different lines of a multi-line expression but a
  mention three lines away in a comment cannot implicate it.

Two exemptions, **both requiring a written reason**:

- inline `# panel-filename-ok: <why>` (within the statement's own lines);
- `tools/panel_filename_allowlist.txt` — `<path>  <why>` per line.

**`tests/test_panel_filename_guard.py`** — 9 self-tests: catches both quoting
styles, ignores a comment naming the files, ignores docstring prose, passes a
resolver call, honours inline and preceding-line markers, and asserts the real
repository is clean plus every allowlist entry exists on disk with a reason.

**`.github/workflows/panel-filename-guard.yml`** — runs on push/PR touching
`tools/`, `alpha_engine/`, `audit_trail/`, `audit_dashboard/`, plus manual
dispatch. Read-only (`contents: read`), ~5 s, commits nothing, so there is no
cascade risk like the one documented for `audit-dashboard.yml`.

## What the repo actually contains

First run (naive, no docstring handling) produced 38 hits, almost all comments.
After the precision work: **5 real sites**, every one legitimate, each now marked:

| site | why it is allowed |
|---|---|
| `hub_observe_scan.py:99` | write target only; reads go through `panel_file`, and its refreshes hold only 5 years |
| `cot_pc_measure.py:47` | fallback when `panel_file` finds nothing |
| `registry_measure.py:51` | `fname()` fallback; `frame()` resolves first |
| `strategy_explorer.py`, `market_neutral_explorer.py` | same fallback pattern (branch-only files, see note) |

Allowlisted by file: `panel_paths.py` (the resolver enumerates both spellings by
design), the checker itself, and `buyhold_baseline.py` (private `data/cache/buyhold`
cache, no dual spelling exists there).

## Verification

- `python3 tools/check_panel_filename_resolution.py` → **exit 0**, "OK: no tool
  builds a sanitised panel filename outside the allowlist."
- The same command before the markers → **exit 1** with the 5 sites listed, so the
  gate has been observed failing, not just passing.
- `python3 -m pytest tests/test_panel_filename_guard.py -q` → **9 passed**.
- Every `code_path` on the hub still resolves (the hub build prints "code links:
  every code_path resolves to a file in this repo").

## Limitations

- The check is textual, not semantic: a filename assembled from pieces
  (`sym + "_1d.csv"` with the `=` stripped elsewhere) can slip through. It covers
  the pattern that actually occurred.
- `strategy_explorer.py` and `market_neutral_explorer.py` are patched in the
  working tree but do not exist on `main`, so the gate's exemption for them is by
  inline marker only if they ever land.
