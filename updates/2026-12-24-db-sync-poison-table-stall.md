# db-sync: a database-scoped 500 wave was waited out as if the host were down

Run **51641287262** (job **159624353264**, head `3313c4fb`) exported **7 of 8**
databases. `ejaguiar1_stocks` managed **79 of its 477 tables in 2135 s** and the
Summary step failed on `***_stocks: partial, 398 table(s) failed`.

Read that run's log and the shape of the loss is not "a slow host". It is a ladder
that could not tell three different things apart.

## What happened

1. Stocks exported 79 tables, then every stocks table it asked answered **HTTP 500**
   - not 503, and not a timeout.
2. The stall logic read two consecutive single-lane refusals as host-wide:
   `1 of 1 answered 5xx at one lane after 2 stall retries, deferring 395 → 397 → 397 →
   396 → 396 → 396 → 396 table(s)`.
3. `_probe`'s three fixed candidates were fractions `1/4`, `1/2`, `3/4` of the queue.
   All three landed inside **one** nine-table alphabetical dead block
   (`fx_algorithms`, `lm_smart_consensus`, `portfolio_comparisons` are members), so
   all three answered 500 at 18:13:27-18:13:44. Every probe candidate was a *stocks*
   table, so the probe could only ever report "this database refuses" - never
   distinguish that from "the host refuses".
4. The ladder consumed `MAX_WAIT_S = 1800` (`30, 60, 120, 240, 300, 480, 480`) and
   gave up: `397 table(s) still failing on 5xx after 1710s of waiting (cap 1800s),
   leaving them for the next run (2129s)`.
5. **1471 s of the 3600 s budget went unspent**, and the host recovered 430 s later
   during `ejaguiar1_tvmoviestrailers`, which exported normally in 453 s.
6. Every retry pass reopened on `at_local_picks` - the queue was rebuilt in the same
   `SHOW TABLES` order each time - and the whole queue was charged a pass at the top
   of the ladder, so nine rungs exhausted `MAX_PASSES` without any request reaching
   396 of the tables. Those were then reported as
   `not attempted - the host refused 2 consecutive request(s)`, which the evidence
   did not support: no request was ever sent to them.

## What changed (`.github/workflows/db-sync-to-mirror.yml`)

- **`_served_by_another_db()`** - the missing discriminator. On a database-scoped 5xx
  wave it lists ONE other database, asks its **middle** table, and returns
  `"db.table"` on success. Two requests, once per database. When it lands, the run
  prints `«dbname»: N table(s) answering 5xx, but <db.table> is being served right
  now - this database's own tables are refusing, not the host` and stops waiting:
  a database that refuses its own tables does not recover because the run slept.
  Probe timeouts are capped (60 s list, 120 s table) so the diagnosis cannot cost
  what the waiting it replaces would have cost.
- **Short cap for a database-only refusal.** `long_window = host_wide and not
  host_serving_elsewhere`; false means `MAX_WAIT_500_S = 300`, so the budget goes to
  the databases behind this one instead of into a sleep that cannot help. The cap line
  also gains `, while other databases were being served` so the log names the reading
  it took.
- **The long cap now scales with the budget the later databases do not need**:
  `max(MAX_WAIT_S, remaining - RESERVE_PER_DB_S * dbs_after)` with
  `RESERVE_PER_DB_S = 480` (tvmoviestrailers, the slowest, measured 453 s). A fixed
  constant cannot know how much budget is left; this one keeps `MAX_WAIT_S` as a
  floor so a short-remaining-budget run does not regress.
- **Retry passes are charged per WAVE at send time**, not for the whole queue when a
  rung is taken. A pass that steps aside on its third table no longer spends a rung
  for all 396 tables behind it.
- **The queue rotates before each pass** (`todo.sort(key=lambda t: (1 if t in sent
  else 0, 0 if last_code.get(t, 0) >= 503 else 1))`): tables nothing has been learned
  about go first, so a retry pass cannot reopen on the table that just refused. `sent`
  is the per-database set the pass already maintains - no second bookkeeping set.
- **The probe sweeps every eighth** (`range(1, 8)`) instead of three fixed fractions,
  because the live dead run was one contiguous alphabetical block that contained all
  three.

## What it costs when it is wrong

A database that is genuinely healthy but slow answers the cross-database probe, so a
real host window is detected by the probe *failing*, which falls back to the previous
host-window behaviour. The wrong direction (probe fails on a serving host) costs one
extra 300 s ladder, not an abandoned database.

## Verification

- `python -m pytest tests/test_db_sync_export_budget.py -q` → **17 passed**.
- `python -m pytest tests/test_db_sync_export_budget.py tests/test_db_export_runner_modes.py -q`
  → **19 passed, 6 skipped** (the skips are the php-binary cases; unchanged).
- `python -c "import yaml; yaml.safe_load(open('.github/workflows/db-sync-to-mirror.yml'))"`
  → ok.
- **The two new tests fail on `origin/main` and only on it.** Pointing the same test
  file at `origin/main`'s own workflow text (`git show origin/main:.github/workflows/
  db-sync-to-mirror.yml` as `WORKFLOW`, everything else unchanged) gives **15 passed, 2
  failed** — exactly `test_a_pass_that_steps_aside_resumes_at_a_table_it_never_sent` and
  `test_a_database_only_refusal_is_not_waited_out_as_a_host_window`. The other 15 were
  green on both, so the two assertions pin this change rather than the harness.
- Measured, one stocks database with 40 dead tables and every other table dead as well
  (so the cross-database probe cannot end the ladder early, leaving the rungs as the only
  thing under test):

  | | requests | tables reached | worst table |
  |---|---|---|---|
  | `origin/main` | 144 | 7 of 40 | 48 asks |
  | this branch | 274 | 22 of 40 | 18 asks |

  The rotation buys reach, not extra patience: the same nine rungs reach three times as
  many tables.
- Re-applied on top of `f463bbda`. Between PR #2672's first push and this one, `main`
  gained the deferred re-run queue (`queue`/`db_index`/`_defer()`, `DEFER_MIN_S`) and the
  probe-vs-count ladder (`host_refused`, `sent`, `per_table_500`, `SERVE_WINDOW_S`).
  Those already own the "wait out a host window" reading, so this change only adds the
  database-scoped half and was re-implemented on their code rather than merged.

## One line outside this change: `ops-ftp-get.yml` pinned below the floor

The PR's `actionlint` job runs the pin ratchet
(`tests/test_action_pin_baseline.py`), and it went red on a file this branch does not
touch: `.github/workflows/ops-ftp-get.yml:99` pinned `actions/upload-artifact@v4`
against a fleet floor of v7 (73 other uses are already v7). It reached `main`
because the commit that added it carried `[skip ci]`, so nothing measured it. Fixed
here with the one-line bump — without it, no workflow-touching PR can go green,
including this one.

`python -m pytest tests/test_action_pin_baseline.py tests/test_workflow_lint_gate.py
-q` → **22 passed**; `actionlint -no-color -shellcheck=` over both files → clean.
