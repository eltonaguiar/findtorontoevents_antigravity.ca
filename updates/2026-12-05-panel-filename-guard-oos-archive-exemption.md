# panel-filename-guard: a research archive tripped the FX gate

## What was broken

`panel-filename-guard` went red on `main` on the merge commit of PR #1470
(`45ce35a60eff`, run [47533417148](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/47533417148)):

```
1 line(s) build a panel filename instead of resolving it:

  tools/hermes_oos_hunt/results/oos_fanout_20261205/scripts/fix_lib.py:35
    p = os.path.join(REPO_HUB, symbol.replace("=", "_") + "_1d.csv")
```

That guard exists because `EURUSD_X_1d.csv` (1,300 rows, 2021+) silently
shadowed `EURUSD=X_1d.csv` (5,971 rows, 2003+) and removed FOREX's in-sample
period — see `updates/2026-12-04-fx-long-history-is-oos.md`. It scans
`tools/**`, which includes research output bundles.

The offending line is not a production reader. `fix_lib.py` is the frozen
script from the 2026-12-05 equity/ETF/penny OOS-hunt pass, carried into the repo
verbatim as the evidence behind the numbers that were promoted:

* every cache path in it is an absolute Windows path
  (`C:/Users/zerou/fte_repo/data/cache/hub_scan`), so it cannot resolve
  anything in a Linux CI checkout;
* its reads target that machine-local cache, not `data/cache/hub_scan/` in the
  repo — the two spellings it sees there are its own inputs, not the panel;
* it never runs in CI (nothing invokes it), so the FX bug cannot recur through
  it.

## What changed

`tools/panel_filename_allowlist.txt` — one entry, with a written reason:

```
tools/hermes_oos_hunt/results/oos_fanout_20261205/scripts/fix_lib.py   Frozen 2026-12-05 OOS-hunt archive from a Windows run: absolute C:/ cache paths, never executes in CI, and its read targets that local cache rather than the repo panel. Kept verbatim as evidence of how the published numbers were produced.
```

The archive is deliberately **not** edited: rewriting it would change the
artifact that backs already-published results, and `panel_paths` cannot help a
script whose inputs live outside the repository. The gate stays strict for
everything that can actually run here — this is a documented per-file
exemption, not a widening of the scan.

Rejected alternative: excluding `tools/**/results/**` from the scan. That would
have silently exempted future research bundles that *do* read the repo panel,
which is the failure mode the gate was built for.

## How it was verified

In a clean worktree of `origin/main` (`665dcefc4c43`):

```
$ python3 tools/check_panel_filename_resolution.py
...
OK: no tool builds a sanitised panel filename outside the allowlist.
   (exit 0; before the change: 1 violation, exit 1)

$ python3 -m pytest tests/test_panel_filename_guard.py -q
9 passed, 2 warnings in 7.00s
```

`tests/test_panel_filename_guard.py::test_allowlist_parses_reasons` also asserts
every allowlisted path exists and carries a non-empty reason, so this entry is
covered by the guard's own evidence.
