# prediction-quality-tracker committed a 692 KB orphan file 24× a day

**Date:** 2026-12-10 · **Cron:** `37 * * * *` → `37 */6 * * *` · **Evidence:** run 48537865790

## What the workflow does

It runs `python alpha_engine/prediction_quality_tracker.py`, force-adds the result and commits it:

```
git add -f alpha_engine/data/prediction_quality_history.json
[main 00dfd3f9] Auto-update prediction quality metrics 2026-12-10 11:42 UTC [skip ci]
1 file changed, 32 insertions(+), 32 deletions(-)
```

That is a real side effect — the run is not a no-op, and the tool works.

## Why the cadence was wrong

Measured on `origin/main`:

| | |
|---|---|
| file size | **707,980 bytes (692 KB)** |
| commits touching it | **16**, all on **2026-12-10** (this pattern started today) |
| `.gitignore` | lists `alpha_engine/data/prediction_quality_history.json` |
| readers | **0** — a grep matches the workflow, the script, `.gitignore` and six prose documents; no `audit_trail/`, `audit_dashboard/` or `alpha_engine/` consumer, and `/audit` has no such source |

So a file that `.gitignore` was told to keep out of the repo is being force-added **every hour**, at 692 KB a copy, for data that
no code reads. Sixteen commits in twelve hours is roughly 11 MB of uncompressed objects (git delta-compresses, so the real growth
is smaller — the point is the pattern, not the exact number).

The `.gitignore` entry came from the 2026-05-25 git-bloat lockdown. A workflow that runs `git add -f` against it defeats that
decision silently, once an hour, forever.

## What changed

`cron: '37 * * * *'` → `cron: '37 */6 * * *'` — **24 commits/day → 4**. The series keeps its shape (a 6-hourly metrics history),
the git history survives, and any external reader of the raw file keeps working. Nothing else in the workflow was touched.

## What was deliberately not changed

I did not remove the commit step. Two options were cheaper still — publish the JSON as a workflow artifact and stop committing
it, or drop the commit entirely — but both change data retention, and whether this series needs to survive 90 days in git is a
product decision I can't make from the logs. The 4× reduction is reversible with one line.

## What the next runs must show

Four commits/day with the same `1 file changed, …` shape. If the metrics series turns out to have no consumer at all, the next
step is to replace the commit with `actions/upload-artifact` and close the bloat question completely.
