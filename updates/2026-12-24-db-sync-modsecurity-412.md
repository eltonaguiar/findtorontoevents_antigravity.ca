# db-sync: a mod_security 412 was read as a per-table fault and cost two databases

Run **51657091584** (job **159677048033**, head `df85157f`) exported **6 of 8**
databases. Six finished cleanly in 20 s; then, at 19:59:41Z:

```
table list failed: HTTP Error 412: Precondition Failed <- denied by modsecurity
```

for `***_stocks` and `***_tvmoviestrailers`. Both databases were never sent a table
request at all, the Summary step failed the run (`a partial sync is a failure, not a
green run`), and the `.ca` mirror stayed stale.

## What the log shows

- `deals` 0 tables, `events` 7/7, `favcreators` 60/60, `memecoin` 58/58, `news` 2/2,
  `sportsbet` 50/50 - all success between 19:59:16 and 19:59:36.
- `stocks`' table **list** succeeded at 19:59:36 (477 tables).
- Its first **table** request, 19:59:41.626, answered 412 `denied by modsecurity`.
- **Every request after that answered 412**, including the deferred re-runs of `stocks`
  and `tvmoviestrailers` at 19:59:56.
- ~180+ requests in ~25 s preceded the block: it is a **request-rate** rule, not the
  payload.

The runner's user agent is not the trigger. Measured from this machine against the same
vhost (`fc/api/ping.php`, with and without the export query string):

| UA | status |
|---|---|
| `GitHub-Actions-DB-Sync/1.0` (what the step sends) | 200 |
| `curl/8.5.0` | 200 |
| `Mozilla/5.0 …` | 200 |
| empty | 200 |
| `Python-urllib/3.11` | **412** |

So there is a UA rule too, but the export step never sends that UA - the block it met is
the rate rule, and it hit **only** the export path.

## Why one block lost two databases

`_server_code(exc)` returned `code if 500 <= code < 600 else 0`. A 412 is not a 5xx, so
it read as **0**, which in this step means *"not the host refusing - this request's own
fault"*:

1. The table-list ladder breaks on `not _server_code(err)`, so it abandoned the database
   on the **first** 412, with no wait at all:
   `if listing is not None or not _server_code(err): break`.
2. `_fetch_table` returned code 0 for every 412, and the pass does
   `retryable.discard(table)` for code 0 - so a blocked table was recorded as permanently
   dead rather than retried.
3. A lone 412 in a one-lane wave was excused by `max(codes) < 502` as a per-table 500.

Every one of those three branches is correct for a real 4xx (a 403 is the token check, and
no wait fixes a wrong secret). None of them is correct for a **firewall block**, which
opens by itself, closes by itself, and has nothing to do with the table asked for.

## The change

One predicate for "the host refused this request":

```python
REFUSAL_CODES = frozenset((412, 429, 500, 502, 503, 504))

def _refusal_code(exc) -> int:
    code = getattr(exc, 'code', None)
    return code if isinstance(code, int) and code in REFUSAL_CODES else 0
```

Used where the decision is *"wait and retry"*:

- the table-list ladder (`listing is not None or not _refusal_code(err)`),
- the per-table classification (`_fetch_table` returns `_refusal_code(err)`, so a 412 lands
  in `retryable` and the ladder below can wait it out),
- the lone-wave excuse now requires `max(codes) == 500` instead of `< 502`, so a 412 is
  never excused as that table's own answer.

`_server_code` keeps its 5xx-only meaning, because `host_wide` and the ladder compare
those codes (`>= 503`) to tell a "not now" host from a "gave up on this" one.

`site_busy()` also counts 412/429 as busy now: the site's own health endpoint answering
412 is the same fact as a 500, and reading it as healthy is what let the block run on.

403 stays fatal, deliberately.

## Verification

Same test file, pointed at `origin/main`'s workflow text versus the branch
(`tests/test_db_sync_export_budget.py`, new `waf_at` / `waf_requests` knob: the next N
requests answer 412, then the host serves):

| | branch | `origin/main` |
|---|---|---|
| `test_a_waf_block_on_the_table_list_is_waited_out_not_abandoned` | pass | **fail** (`table list failed: HTTP Error 412`) |
| `test_a_waf_block_on_a_table_is_retried_not_recorded_as_a_dead_table` | pass | **fail** (`partial` at 7/8) |
| whole file | 19 passed | 17 passed, 2 failed |

Also: `tests/test_db_export_runner_modes.py` → 21 passed, 6 skipped (no local php);
`tests/test_action_pin_baseline.py` + `tests/test_workflow_lint_gate.py` → 22 passed;
`actionlint -no-color -shellcheck=` clean; `yaml.safe_load` ok.

## Residual risk

A **permanent** 412 on the export path (a firewall ruleset deployed for that URL, not a
rate window) now costs waiting instead of failing instantly: the list ladder walks
`PAUSES` until the export budget can no longer cover the next rung, bounded by
`EXPORT_BUDGET_S` (3600 s). That is the intended trade - a rate block is what this host
actually does, measured above, and it lifts in minutes - but it means a misconfigured
ruleset shows up as a slow run rather than a fast failure. The deploy step's own 200 is
what distinguishes the two before the export starts.
