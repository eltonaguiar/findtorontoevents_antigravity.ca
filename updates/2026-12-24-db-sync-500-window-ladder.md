# db-sync-to-mirror: a 500 refusal window is waited out, not abandoned

Run [`51635681658`](https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/51635681658)
exported **79 of 477** `ejaguiar1_stocks` tables and then left the database behind with
**3168 s of its own 3600 s budget unspent**. 97 s later the same host served
`ejaguiar1_tvmoviestrailers` **15 tables of 15 in 3 s** (`17:44:32`). The host was not broken;
the export step had decided it was broken and could not change its mind.

## The defect

The export ladder picks its wait from the HTTP status code:

```python
host_wide = any(last_code.get(t, 0) >= 503 for t in todo)
cap = MAX_WAIT_S if host_wide else MAX_WAIT_500_S   # 1800 s : 300 s
```

`>= 503` is the code for "everything, not now". **This host never sends 503 while refusing.**
It sends `500` — the stock XHTML error page of a PHP child that died on the request — for
every database it will not serve. Read as `500`, the code means "this one table", so the
ladder applied the 300 s per-table cap to a whole-host outage: it waited 30 → 60 → 120 s
(210 s), printed

```
18 table(s) still failing on 5xx after 210s of waiting (cap 300s, host answered 500 not 503)
```

and moved to the next database, 397 tables short, with 53 minutes of budget still available.
The next database landed 15/15 at `17:44:32`, three seconds after the stocks pass quit.

Two facts make the status code unusable as the discriminator:

* A *handled* per-table failure is never a 500. `scripts/db_export_runner.php:226-248`
  answers it `200` with `status: partial` and the reason in `errors[]`. A bare 500 body is
  the host's XHTML error page — a dead PHP process, or the host refusing that slice.
* The tables refused are not per-table casualties. In run `51635681658` the refusals arrive
  as a **contiguous block of `SHOW TABLES` order** (`at_local_picks`,
  `at_local_pnl_backfill_log`, `at_permutation_picks`), and the client's own probe tables
  (`fx_algorithms`, `lm_smart_consensus`, `portfolio_comparisons`, `fx_algo_performance`,
  `lm_snapshots`, `portfolio_daily_equity`) also answered 500 and exported **later in the
  same run**. Run `51589533963` adds `at_pick_audit_trail`.

## The fix

Select the cap on **evidence**, not on the code. Three terms, all in
`.github/workflows/db-sync-to-mirror.yml`:

1. **`host_refused` — the probe decides.** The existing probe already asks tables this pass
   has not sent. `sent` now records every table the database has ever requested, and a
   refusal only counts as evidence about the host when it hits tables that were **never
   sent**: a table that already failed once is a per-table answer by definition. All fresh
   tables refused → `host_refused = True` → long ladder. Any table served (wave or probe) →
   cleared, because a host that serves anything is not in a window.

2. **Proportion.** `2 * len(todo) > len(tables)` — a window refuses the database; a broken
   table is a residue. 397 of 477 is a window. 2 of 477, or 2 of 20, is not. This is what
   keeps the permanently dead tables on the 300 s ladder, and it is also the whole evidence
   available to a one-table database, which has nothing left to probe.

3. **Revoked excuses.** The lone-500 path excuses a table that answers 500 in the seconds
   after another table landed. Inside a window that opens on that boundary it excuses a
   *healthy* table. A probe that proves the host refuses everything now withdraws any excuse
   given since the last table actually landed (`excused_at[t] >= served[0]`), because those
   were never about the table. Excuses given while the host was demonstrably serving stay,
   which is what keeps the dead tables on the short ladder.

Plus two pieces of bookkeeping the above needs: `code_at[t] = served[0]` at every code
recording site, so a 503 "current" test (`code_at >= served[0]`) stops a code recorded inside
a closed window from pinning `host_wide` for the rest of the database; and an honest cap
message — when `waited` is already past `cap`, the log now says how much of the wait was
spent inside a window instead of `cap 300s`, which was the contradictory line above.

`MAX_WAIT_500_S` was **not** raised. The 300 s cap is a deliberate budget guard: a table that
is permanently dead on a host that is demonstrably serving must cost seconds, not the run.
The bug was that the cap was selected on wrong evidence, not that 300 s is the wrong number.

## Verification

`tests/test_db_sync_export_budget.py` → **13 passed**. The new test
`test_a_500_refusal_window_is_waited_out_not_abandoned` drives the workflow's real export
block against a fake endpoint with a virtual clock: the host serves 2 tables, then answers
500 to everything for 400 s. It **fails on the unpatched workflow** with the production log
line (`... cap 300s, host answered 500 not 503 ...`, `Total exported: 7/8`) and passes with
the patch (`8/8`, all of `h1..h5` in the decompressed stocks dump).

Simulation: the real extracted export script against a modelled host (fake
`urllib.request.urlopen`, virtual clock, `time.sleep` → clock advance), 20 tables = 18
healthy + 2 permanently dead, budget 3600 s.

| case | host | pristine | patched |
|---|---|---|---|
| A | healthy, 2 dead tables, no window | 18/18, 344 s | **identical** (18/18, 344 s) |
| B | 500 window 2 s..620 s | **1/18**, 342 s, `cap 300s, host answered 500 not 503` | **18/18**, 945 s, honest window message |
| C | 503 window 2 s..620 s | 18/18, 1995 s, `cap 1800s` | **identical** behaviour (18/18, 945 s) |
| D | 500 window 40 s..500 s (opens after every table was tried) | 16/18, 371 s | **identical** (16/18, 371 s) |

Case B pristine reproduces the production log line verbatim. Case D is the case where no
fresh table is left to probe, so the evidence is genuinely ambiguous — parity with the
unpatched behaviour is the acceptance bar there, not a bigger number.

Two regressions were found by this table and closed before the patch was proposed: without
`sent`/`asked_fresh`, probing an already-dead table convicted the host and burned 1710 s
(case A); without `code_at >= served[0]`, a table whose last attempt fell inside a 503 window
pinned `host_wide` and burned 1710 s (case C).

## Known trade-off

A database with a single table has no fresh table to probe, so proportion is its only
evidence: `2 * 1 > 1` reads as a window and a permanently dead one-table database now waits
up to `MAX_WAIT_S` = 1800 s instead of 300 s. That is bounded by the same `MAX_WAIT_S` the
503 path has always used, and the export budget guard still stops starting tables when the
budget is spent and reports `db-sync incomplete`, so the worst case is a visible partial
export, not a silent one. The alternative — the 300 s cap — is what lost 397 tables.
