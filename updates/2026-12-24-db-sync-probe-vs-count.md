# db-sync: one cap, two kinds of evidence (count from #2646, probe from #2647)

**Date:** 2026-12-24
**Workflow:** `.github/workflows/db-sync-to-mirror.yml` (export step)
**Supersedes:** #2647 (closed, branched off `main` before #2646 merged)
**Layers on:** #2646 (`3313c4fb`, merged 18:11:30Z) — does not revert it

## Why this is one rule, not two PRs

#2646 and #2647 diagnosed the same production event — run
[51635681658](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51635681658)
abandoning 397 of 477 `ejaguiar1_stocks` tables while the host answered `500`
(never `503`) — and each rewrote the same classifier. Merged as two commits they
fight: `git merge-tree --write-tree --name-only origin/main 0ad48dc4512c`
reports 5 conflict hunks, and taking #2647's side deletes `WINDOW_TABLES`, i.e.
it reverts #2646's rule.

So this branch is cut from `origin/main` **after** `3313c4fb` and keeps both
mechanisms inside the one expression that already existed:

```python
window = len([t for t in todo if t not in per_table_500]) > WINDOW_TABLES      # #2646
host_wide = (
    host_refused[0]                                              # probe  (#2647)
    or window                                                    # count  (#2646)
    or 2 * len(todo) > len(tables)                               # proportion (#2647)
    or any(last_code.get(t, 0) >= 503                            # a CURRENT 503
           and code_at.get(t, 0.0) >= served[0]                  #   (#2647)
           for t in todo))
cap = MAX_WAIT_S if host_wide else MAX_WAIT_500_S                # one cap
```

There is exactly one cap expression. `window` no longer gets its own
`host_wide or window` branch at the cap, and no second wait is computed
anywhere.

## What each kind of evidence is for

**Count (#2646).** A 500 from one table says something about that table; a 500
from a hundred unsent ones says the host is not serving. `WINDOW_TABLES`
(`EXPORT_WINDOW_TABLES`, default 8) draws the line; tables already proven to
fail on their own are excluded so they keep the short cap. This is what reads
run 51635681658 correctly with no extra request.

**Probe (#2647).** The same reading, on evidence, for the case the count is
blind to: a window that opens **after** most of the database has landed. 40
tables, 35 served, then 500 on everything for 400 s — five tables is not a wave,
is not a majority, and carries no 503, so the count picks the 300 s cap and
abandons five tables the host will serve once it is back. The pass asks a table
it has **never sent** (`host_refused`, `sent`): refused too means the host,
whatever code it chose; served means the failed table was the problem and the
pass keeps moving.

Two corrections the probe carries, both regression-tested here:

* a probe that refuses is evidence about the host, so it **withdraws** any
  lone-500 per-table excuse given since the last table actually landed
  (`excused_at >= served[0]`) — inside a window opening on that boundary the
  old path excused a healthy table;
* `code_at[t] >= served[0]` makes a 503 **current**, so a code recorded inside
  a closed window cannot pin `host_wide` for the rest of the database.

## Old #2647 diff — every hunk dropped, and why

| Dropped | Why |
|---|---|
| `- WINDOW_TABLES = int(os.environ.get('EXPORT_WINDOW_TABLES', '8'))` | The branch was cut before #2646 merged and deleted the line #2646 added. Keeping the deletion would revert the merged rule. |
| `- window = len([t for t in todo if t not in per_table_500]) > WINDOW_TABLES` | Same: removed because the name was undefined on that base. It is back, and now feeds `host_wide`. |
| `cap = MAX_WAIT_S if host_wide else MAX_WAIT_500_S` presented as a *replacement* for `host_wide or window` | It was a revert of #2646's cap. Here the same line is the *only* cap and `window` is inside `host_wide`, so both fixes survive. |
| `tests/test_db_sync_export_budget.py::test_a_500_refusal_window_is_waited_out_not_abandoned` (68 lines, `refuse_after`/`refuse_for` endpoint) | It drives "a window that closes is waited out", which #2646 already lands as `test_a_host_window_that_closes_is_waited_out` (16 tables, 20 refusals, 8/8 after). Keeping both would pin the same behaviour twice. The `refuse_after`/`refuse_for` fake host is kept, because the new test needs a window that opens **late**. |
| `updates/2026-12-24-db-sync-500-window-ladder.md` | Describes #2646's rule as absent. #2646's `updates/2026-12-24-db-sync-window-vs-dead-table.md` stays authoritative for the count; this file covers the layer. |

Everything else from #2647 is carried over unchanged: `code_at`, `excused_at`,
`host_refused`, `sent`, the `_probe` refused/fresh accounting, the excuse
withdrawal, `code_at[t] = served[0]` at both places a code is recorded, and the
honest cap message for `waited > cap`.

## Tests

`tests/test_db_sync_export_budget.py` 14 → 15. The new one is
`test_a_late_500_window_too_small_to_count_is_proved_by_a_probe`: 40 stocks
tables, 35 served, then 500 to everything for 400 s (virtual clock).

* passes here — 8/8, every table in the dump, `cap 300s` nowhere, and the
  healthy table the window excused is re-tried;
* **fails on `origin/main`** — `Total exported: 7/8`, one table lost:
  `7/8 in 570s`, `ejaguiar1_stocks: partial, 1 table(s) failed`. That is #2646's
  residual risk, reproduced.

Both #2646 tests still pass (`test_a_500_wave_over_the_whole_database_is_read_as_a_host_window`,
`test_a_host_window_that_closes_is_waited_out`), as do the per-table and
all-dead cases, so the count rule is neither reverted nor weakened.

## Cost

One extra request per pass, and only after a pass has already been refused;
`probed`/`sent` stop it repeating. The long ladder is still bounded by
`MAX_WAIT_S` (1800 s) and by the export budget.
