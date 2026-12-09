# GHA tracker: stop re-downloading logs that are already on disk

Date: 2026-12-08
Owner: buffy

## What was broken

`tools/gha_job_tracker.py` documented a behaviour it did not implement:

> Re-running is safe and resumable: workflows already having N runs recorded are
> skipped, and per-run log extraction is keyed on `run_id`.

There was no such check. `track_workflow()` fetched the runs listing, then called
`GET /runs/{id}/jobs` and downloaded the run's log zip **for every run in the
window on every pass**. A second pass over unchanged data cost the same ~2,071 API
calls as the first and rewrote byte-identical rows — against a 5,000/hour budget
shared with other automation, that is the difference between two refreshes an hour
and one.

Nothing was corrupt, but the cost was real: the 12:39Z refresh used 2,071 calls
for 420 workflows / 823 runs in the window.

## What changed

A run is **fresh** — and skipped without any fetch — when all of these hold:

1. it is already stored as `status = 'completed'`;
2. the incoming `run_attempt` equals the stored one;
3. it has jobs recorded and **every** job has `log_path` (its log text is on disk).

Implementation notes that matter:

- **The check runs before the run row is upserted.** The first draft checked after
  the `INSERT OR REPLACE`, which had already overwritten the stored attempt — so a
  rerun looked unchanged and the guard could never fire. Caught while writing the
  rerun test; the check now happens first.
- **`run_attempt` is the rerun key, not `run_id`.** A rerun keeps the `run_id` and
  bumps the attempt, and the new attempt writes new logs; skipping on `run_id`
  alone would freeze the superseded attempt's findings forever.
- **A partial run is retried, not frozen.** If any job has no `log_path` (log
  expired upstream, interrupted pass, split zip) the run is collected again.
- **In-progress runs record metadata but download nothing.** There is no final log
  artefact to fetch; the previous code spent a call to receive a redirect/404.
- **`--force`** re-fetches jobs and logs even when the run is fresh, for when the
  miner's patterns changed and the stored text must be re-read (`--remine` remains
  the free path for that).

## Verification

Unit tests — `tests/test_gha_job_tracker_cache.py`, **9 passed**:

- unknown run is not fresh; completed + every log is fresh;
- rerun (`attempt` 1 → 2) is **not** fresh and is collected again;
- run missing one job's log is not fresh;
- in-progress run is not fresh;
- a second pass makes exactly **one** call (the runs listing) and downloads
  nothing;
- `--force` re-fetches a fresh run;
- in-progress run records jobs but fetches no log.

Call-count measurement — live DB copy, real code, stubbed transport so the count
is the code's actual call pattern (no network):

```
workflows=420  runs_seen=823
calls: list_runs=420  jobs=80  logs=38  TOTAL=618
baseline (no skip gate): every run costs jobs+logs = 2066
```

**2,066 → 618 calls, −70%.** The baseline model reproduces the real 2,071-call
pass to within 5 calls, which is what makes the comparison credible: the stub is
not inventing a cheaper workload, it is replaying the one that actually ran.

Also observed during the measurement: 2 runs were `in_progress` and correctly
recorded without a log download.

## Limits

- This is a *transport* saving, not a data saving. It does not add run history; the
  latest-2-runs window is unchanged.
- A genuinely new run still costs its jobs page plus one log download, as it must.
- `--force` restores the old full-cost behaviour by design.

Paper only. Tracker data; no trading decision depends on this.
