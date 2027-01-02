# auto-shutdown monitor: exclude resolver fake closes without breaking the SQL (#2854, PR #2885)

## What was broken

PR #2885 added `_FAKE_RESOLVE_EXCLUDED = "exit_reason IS NULL OR exit_reason NOT LIKE 'RESOLVE_FAILED%'"`
to `DIAGNOSIS_SQL`, `STRATEGY_SQL` and `STATUS_SQL` in `tools/auto_shutdown_monitor.py`.

Those three queries are executed with parameters (`cursor.execute(DIAGNOSIS_SQL, (source, last_n))`,
`cursor.execute(STRATEGY_SQL, (source, last_n, MIN_STRATEGY_TRADES))`,
`cursor.execute(STATUS_SQL, (source, last_n))`). pymysql's paramstyle is `pyformat`, and it formats a
query with args as `query % escaped_args`. The lone `%` in the LIKE pattern is then read as a format
specifier:

```
ValueError: unsupported format character ''' (0x27) at index 246
```

for all three SQLs. `origin/main` executes fine, so the PR would have broken the nightly gate at
runtime while its own test run stayed green: the existing fake cursors never format the SQL.

## What changed

`tools/auto_shutdown_monitor.py`

- `_FAKE_RESOLVE_REASONS = ("RESOLVE_FAILED_BREAKEVEN", "RESOLVE_FAILED_MAX_RETRIES")` - the exact two
  reasons the resolver writes on a failed live-price fetch (`alpha_engine/outcome_resolver.py`).
- `_FAKE_RESOLVE_EXCLUDED = "exit_reason IS NULL OR exit_reason NOT IN (...)"` - no LIKE, so no `%`
  to escape, and no wildcard that would also drop a future `RESOLVE_FAILED_*` row that is a real
  close. Semantics are exact: NULL exit_reason and every other reason (genuine flat trades included)
  stay; only the two fake-close reasons go.

`tests/test_auto_shutdown_monitor_drawdown.py` (+4 tests, 53 -> 57)

- `test_gate_queries_format_with_their_real_params[DIAGNOSIS_SQL|STRATEGY_SQL|STATUS_SQL]` runs each
  real query string through `pymysql.cursors.Cursor.mogrify` with the params the monitor actually
  passes. A bare `%` fails here; before the fix all three raised.
- `test_fake_resolve_predicate_keeps_nulls_and_real_closes` evaluates the predicate in sqlite over
  NULL, `''`, `TP_HIT`, `TIME_EXIT`, `SL_HIT`, both fake reasons and `RESOLVE_FAILED_SOMETHING_ELSE`.
  It asserts the two fake reasons are the only ones dropped.

Mutation check: with the pre-fix code restored, the 4 new tests fail (3 mogrify ValueErrors + the
wildcard assertion) and the other 53 pass.

## Verification

```
pytest tests/test_auto_shutdown_monitor_drawdown.py -q
57 passed in 1.81s

# pre-fix code, new tests only
4 failed, 53 deselected in 2.54s
```

No workflow file changed, so actionlint was not run.

Interaction with PR #2888 (`feat/monitor-blocked-verdict`): that branch does not touch the three gate
SQLs and contains no `LIKE '%...'` pattern, so it has no `%` bug of its own. Applying this patch on top
of it (temp worktree, 3-way) leaves 63 passed
(`tests/test_auto_shutdown_monitor_drawdown.py` + `tests/test_auto_shutdown_monitor_blocked.py`).

## Correction to the PR body

bond_scanner has zero `RESOLVE_FAILED` rows in its last 100 closes, so this change cannot be what
makes its Sharpe -8.99 look flat. The body no longer claims that; the exclusion is justified by the
rows themselves being non-trades, for whichever source has them.
