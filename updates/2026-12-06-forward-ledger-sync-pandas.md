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

## Note

This is a different failure from the *workflow_dispatch* failures on the
dashboard link — those are almost all one-off manual runs from 2026-11-26 on
workflows that have not run since (see the census in issue #1389), not live
breakage.
