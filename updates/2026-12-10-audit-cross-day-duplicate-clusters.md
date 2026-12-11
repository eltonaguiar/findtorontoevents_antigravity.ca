# Naming the "ghost rows": a read-only cross-day duplicate report

## Where this came from

`/audit`'s DB-health panel reports `ghost_rows: 24,066` (checked at 2026-12-10T01:05:51Z, `data.tier: red`) with no way to
see what they are. Last cycle traced them: 24,066 rows = 14.8% of `trading_picks`, all inside 11 cohorts, 10 of them
`MEMECOIN` / `meta_strategy` and one `EQUITY` / `vt_equity_two_day_rsi_reversal`, the largest being

```
DOGEUSDT LONG  pnl_pct = 1.3226   n = 3,569   distinct_entries = 1
```

## Why the existing dedupe does not catch them

`sync()` already dedupes, and the design is deliberate - the code says so at the pre-fetch:

> the `uq_trading_picks_dedup` UNIQUE constraint uses `created_at`, but `created_at` is NULL for many sources (e.g.
> mega_mutation). MySQL treats NULL != NULL in UNIQUE indexes, so the constraint silently allows duplicate closed-state
> rows. Fix: fetch all `(source_system, symbol, entry_price, exit_price, DATE(closed_at))` tuples and skip rows that
> already exist.

The soft-dedup key is `(source_system, symbol, entry_price, exit_price, closed_date)`. **The day is in the key.** A pick
re-closed on a later day is therefore a legitimately-new key, and one trade identity can accumulate one row per day - which
is exactly the shape of a cohort with 3,569 rows and one entry price.

Counting the day is defensible: without an entry timestamp on the row, two genuinely separate trades with the same entry
and exit price would otherwise be collapsed. That is why this change does **not** touch the key.

## What this adds

`python -m alpha_engine.mysql_trading_sync --audit-duplicates [--min-rows N]`

- Runs one read-only `GROUP BY source_system, symbol, ROUND(entry_price,6), ROUND(exit_price,6)` with
  `HAVING COUNT(*) >= N AND COUNT(DISTINCT DATE(closed_at)) >= 2`, ordered by size.
- Prints each cluster with its row count and the number of distinct close days, and emits a `::warning title=ghost rows::`
  for clusters of 1,000+ rows spanning more than one day.
- Exits 0 on success, 2 if it cannot connect. Writes nothing.

So the next operator gets the offender list from a command instead of reverse-engineering a health JSON.

## What is verified, and what is not

**Verified:** `py_compile` clean; `ghost_clusters()` driven against a fake cursor returns the expected tuples and builds the
SQL with `GROUP BY` and `COUNT(DISTINCT DATE(closed_at))` and params `(50, 2, 25)`; every column referenced
(`source_system, symbol, entry_price, exit_price, closed_at, status`) exists in `trading_picks`' DDL in the same file, and
the `status NOT IN ('OPEN','ABANDONED','FLAT')` predicate matches the existing pre-fetch.

**Not verified:** the query has not been executed against the live MySQL, because this host has no database credentials. It
is read-only and flag-gated, but "the SQL parses and the columns exist" is weaker than "it ran and returned rows" - and the
first person to run it should say so in the PR.

## Why not fix the duplication itself

Collapsing the key risks merging genuinely distinct trades, and the correct fix needs an entry timestamp the row does not
carry. Deleting rows would also destroy the only evidence of the pattern. Detection first; the dedupe change wants a
decision from whoever owns the data, with the cluster report in hand.
