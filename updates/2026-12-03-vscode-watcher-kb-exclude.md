# 2026-12-03 — VS Code watcher: exclude `.kb` + archive trees

## Problem

`python3 tools/vscode_watch_load.py --scope watch` reported **4,918** in-scope
directories. Top offender: **`.kb/` at 2,441 dirs** (~3.7% of the 65,536 inotify
budget alone) — harvest clones (`hub-on-main`, `harvest-merge`), not day-to-day
source. Budget flag fired at the default 1% threshold.

## Change

Extended `.vscode/settings.json` `files.watcherExclude` / `search.exclude` /
`files.exclude` / `python.analysis.exclude` with:

- `.kb/**`, `.archive/**`
- snapshot trees: `final_2026_11_14/**`, `2026-11-14/**`, `final_v2/**`, `final_v4/**`
- noise: `WIRED_IN/**`, `KIMI_RISEOFTHECLAW/**`, `STOCKSUNIFY/**`, `swarm_runs/**`, `artifacts/**`, `logs/**`
- binary globs on watcher: `*.parquet`, `*.db`, `*.sqlite*`, `*.joblib`, `*.pkl`

## After

```
python3 tools/vscode_watch_load.py --scope watch --fail-on-budget
```

Expect dirs roughly halved (`.kb` gone); no top-level tree over 1% budget.
**Reload the Cursor window** so the file watcher restarts — excludes are not live.
