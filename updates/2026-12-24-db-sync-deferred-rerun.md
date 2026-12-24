# DB-Sync: one deferred re-run instead of spending the budget on a refused table

Date: 2026-12-24
File: `.github/workflows/db-sync-to-mirror.yml` (step "Export databases from findtorontoevents.ca")
Card: Home-60

## What was broken

Run [`51641287262`](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51641287262)
(`workflow_dispatch`, 2026-12-24T18:11:35Z) is the clearest case:

```
18:12:30  Exporting ejaguiar1_stocks...
18:13:28    stocks: 1/1 refused at one lane, retrying it after 15s (1/2) (100s)
...         8 identical rounds, 15s / 60s / 120s / 240s / 300s / 480s apart
18:47:22    stocks: partial - ['stocks.at_local_picks: HTTP Error 500 ...',
                              'stocks.at_local_pnl_backfill_log: not attempted - the host
                               refused 2 consecutive request(s)',
                              'stocks.at_permutation_picks: not attempted - ...']
18:47:53  tvmoviestrailers: table list refused, idling 30s
18:54:56  Total exported: 7/8 in 2588s
          Errors: ['stocks: partial, 398 table(s) failed']
```

One table (`at_local_picks`) held the pass for 2014 s of a 3600 s budget. Then
`stocks` was abandoned with 398 of 477 tables unattempted, the next database was
served (or idled normally), and the run ended **with 1354 s of budget unspent and
no second chance scheduled** — the export loop was a single `for dbname in databases`
pass. The mirror went stale for 398 tables that a re-listing seconds later would
have recovered: the earlier run `51635681658` shows exactly that, `tvmoviestrailers`
listing HTTP 500 at 17:42:58 and 17:43:29 and then landing 15/15 at 17:44:32.

The `host_wide` / probe half of the fix already landed in #2653
(`27cbb6884083`): `host_wide` at `:1071-1077` ORs `host_refused[0]`, the count
window, the half-database rule and the current-503 rule, and `:1094` sets
`cap = MAX_WAIT_S if host_wide else MAX_WAIT_500_S`. That stops the ladder from
capping early on a per-table failure. It does not give an abandoned database a
second pass, which is what this change adds.

## What changed

1. **The export loop is a queue, not a `for`.** `queue = list(databases)` with
   `attempted`, `done`, `db_errors` (per database, LAST attempt only) and
   `landed` (tables in the dump on disk). The head of the loop pops the database's
   previous errors, so a recovered database cannot leave the run red and a
   database that recovered *fewer* tables cannot read as one that recovered all.
2. **`_defer()` queues a database once more, after every later database.** Called
   only where tables were left undumped: table-list failure, no tables returned,
   nothing exported, partial. Not called on a whole-dump decode failure (a fault,
   not a host window) or on a success path. It refuses a second deferral, refuses
   when the database is already queued, and refuses when less than
   `EXPORT_DEFER_MIN_S` (default 600 s) of budget is left — a re-run that cannot
   make progress should leave the leftovers to the next scheduled run.
3. **The retry re-exports the whole database** rather than merging the missing
   tables into the dump on disk: one vintage per dump, no foreign-key ordering
   risk from appending tables out of listing order, and the code path is identical
   to a first pass.
4. **A retry may not shrink the dump.** If the pass lands fewer tables than
   `landed[dbname]`, the existing file is kept and the error says so. The import
   only replaces the tables a dump carries, so the fuller earlier file leaves less
   of the mirror stale.
5. **The report is rebuilt from the last attempt of each database**:
   `errors = [e for db in dict.fromkeys(queue) for e in db_errors.get(db, [])]`,
   `exported = len(done)` (distinct complete databases — the queue holds a
   database twice when it was deferred). The status JSON, the `Total exported`
   line, the `::warning`s, and the `exported == 0` abort are unchanged.

## Verification

Static shape:

```
$ python3 -c "import yaml;yaml.safe_load(open('.github/workflows/db-sync-to-mirror.yml'))"   # OK
$ # extract the export heredoc, dedent 10 spaces, py_compile it                              # OK
```

Behaviour, against a stubbed host shaped like `51641287262` (no network, no
sleeps: `urllib.request.urlopen` and `time.sleep` replaced, `EXPORT_MAX_WORKERS=1`).
`stocks` is 7th of 8, `tvmoviestrailers` last; the host refuses stocks' table tail
until tvmoviestrailers is answered.

| scenario | host | result |
|---|---|---|
| `recover` | stocks loses 8/10 tables, tvmoviestrailers then served | stocks re-listed **after** tvmoviestrailers, 10/10 in the dump, `exported=8/8`, `errors=[]` |
| `list_recover` | stocks' table **list** refused all pass, answered on the retry | retry after the next database, 10/10, `errors=[]`, 8/8 |
| `no_regress` | retry flaps again and lands 4/10 | 8/10 dump kept, error `partial, 6 table(s) failed, the dump holds 8/10 table(s)`, `exported=7/8` |
| `budget` | `EXPORT_DEFER_MIN_S=100000` | one pass only, no re-run queued, 8/10 dump kept |

Each scenario asserted the request order as well as the outcome: the retry's
`LIST` is the last `stocks` request in the log and comes after
`tvmoviestrailers`, i.e. the deferred pass runs at the end of the queue.

## Risk

- Worst case, a database that fails is fetched twice per run, once. With
  `EXPORT_DEFER_MIN_S=600` that cannot start with less than 10 minutes left, and
  the pass is capped at one retry per database per run by `attempted`.
- The mirror's import path is untouched: the dumps are the same files with the
  same names, only written by a later pass.
