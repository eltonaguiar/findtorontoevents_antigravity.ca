# forward-ledger-sync: every scheduled run died on `ModuleNotFoundError: pandas`

**Date:** 2026-12-06
**Workflow:** `.github/workflows/forward-ledger-sync.yml`
**Failing run:** 47614125694 (schedule, 2026-12-06 05:39Z, job `sync`, step *Sync closed picks into the ledger*)

## What was broken

The `sync` job never installed the Python dependencies of the tool it runs.
The only `pip install` in the job was on the *Refresh benchmark closes* step:

```yaml
python3 -m pip install --quiet requests   # build_benchmark_prices fetches lazily
```

`tools/forward_tracker.py` imports pandas at module scope and uses it heavily
(`read_csv`, `Series`, `MultiIndex`, `concat`), and `tools/build_forward_clock.py`
imports `forward_tracker`. So the very next step failed immediately:

```
File ".../tools/forward_tracker.py", line 26, in <module>
    import pandas as pd
ModuleNotFoundError: No module named 'pandas'
##[error]Process completed with exit code 1.
```

The run failed 30 s after it started, before writing a single ledger row. Steps
*Show verdict after sync*, *Build dashboard clock panel data* and *Commit ledger
changes only* were all skipped, so the forward ledger silently stopped being
updated on schedule.

## The fix

Install the dependency in the step that needs it, with a comment explaining why:

```yaml
- name: Sync closed picks into the ledger
  run: |
    # 2026-12-06: tools/forward_tracker.py imports pandas at module scope
    # (read_csv / Series / MultiIndex in the panel loader). The job never
    # installed it, so every scheduled run died on ModuleNotFoundError
    # before writing a single row. requests stays for the lazy fetchers.
    python3 -m pip install --quiet pandas requests
    FLAG=""
```

`requests` is kept because `build_benchmark_prices.py` fetches lazily.

## Verification

* `python -c "import forward_tracker, build_forward_clock"` → imports OK (both
  transitively import pandas; proves the module-level import is the only blocker).
* `yaml.safe_load` parses the workflow; `jobs: ['sync']`.
* Grepped every `python3` invocation in the workflow: only
  `tools/forward_tracker.py` (sync + status) and `tools/build_forward_clock.py`
  need pandas, and both run after the install in the same job.
* Post-merge: dispatched the workflow manually and confirmed a green run.

## Second failure, uncovered once pandas was installed: a silent revert of #1475

With the sync step passing, the job reached *Build dashboard clock panel data*
and died on the **exact error #1475 fixed on 2026-12-05**:

```
File ".../tools/build_forward_clock.py", line 31, in <module>
    import forward_tracker as ft
AttributeError: module 'forward_tracker' has no attribute 'load_plan'
```

`tools/build_forward_clock.py` is supposed to import
`tools/forward_tracker_of_edges.py` — the module that actually owns
`state/forward_test/plan.json` and defines `load_plan`, `load_trades`, `decide`
and `interim_verdict`. `tools/forward_tracker.py` is the HERMES daily-bars
tracker and has none of them.

Why it came back: three automated **data** commits on 2026-12-05 reverted the
file, flip-flopping it twice in seven minutes and taking its regression test
with it:

| commit | message | effect |
|---|---|---|
| `026bbdd934dc` | Prediction market signals … `[skip ci]` | reverts `import forward_tracker_of_edges` → `import forward_tracker` |
| `b2dce5808ccd` | Signal Engine scan … `[skip ci]` | restores it |
| `17e8f8d0c89b` | Gainer scan … `[skip ci]` | reverts it again |

The same three commits also wiped the `YF_TICKER = {"VIX": "^VIX", "VIX3M": "^VIX3M"}`
mapping out of `tools/forward_tracker.py`, and deleted the guard test
(`test_forward_tracker_cache.py` lost its `forward_tracker_of_edges` import
assertion — 13 tests became 11). These commits claim `[skip ci]` yet touch
`.github/workflows/`, `.github/scripts/safe_push.sh` and `tools/*.py`, i.e. they
are whole-tree commits from a stale checkout, not data refreshes. That is the
documented silent-file-revert pattern and it is *not* fixed here — see the
follow-ups.

Restored the last-good state of all three files from `d2b6fd81f68d`:
`tools/build_forward_clock.py`, `tools/forward_tracker.py`,
`tests/test_forward_tracker_cache.py`.

## Note

This is a different failure from the *workflow_dispatch* failures on the
dashboard link — those are almost all one-off manual runs from 2026-11-26 on
workflows that have not run since (see the census in issue #1389), not live
breakage.

## Follow-up (not done here)

The 2026-12-05 data commits reverted unrelated source. Whoever owns the
`Prediction market signals` / `Signal Engine scan` / `Gainer scan` commit steps
should stop committing a whole tree from a possibly-stale checkout — commit
only the paths the job wrote, or `git pull --rebase` immediately before the
commit and assert `git diff --cached --stat` contains no `.py`/`.yml` paths.
