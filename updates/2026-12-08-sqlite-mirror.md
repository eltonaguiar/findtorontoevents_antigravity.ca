# `tools/sqlite_mirror.py`: nine databases readable in one document

**Date:** 2026-12-08
**Type:** new tool (read-only), prompted by "confirm the path to your sqlite database and
mirror it to JSON for easy digestion of the latest state"

## The problem this answers

There is no single "the database". The repo keeps its local state in **nine** SQLite files
spread across subprojects, and answering "what is in there right now" meant opening each one
with `sqlite3`, remembering which table matters, and doing it again the next day:

| Path | Size | Last written |
|---|---|---|
| `reports/gha_tracker/gha_job_tracker.sqlite3` | 4.1M | 2026-12-08 17:20Z (the current-state DB) |
| `coinglass_strategies/data/coinglass.db` | 70M | 2026-12-05 |
| `meta_strategy/data/meta_strategy.db` | 25M | 2026-12-05 |
| `audit_trail/audit_trail.db` | 1.1M | 2026-12-05 |
| `incubator/forward_test.db` | 740K | 2026-12-05 |
| `battleground/data/dna_factory.db` | 112K | 2026-12-05 |
| `data/gha_verdict_cache.db` | 72K | 2026-12-07 |
| `trading/data/positions.db` | 24K | 2026-11-19 |
| `quan_engine/data/quan_engine.db` | **0 bytes** | 2026-12-04 |

`.kb/hub-serve-main/`, `.kb/harvest-merge/`, `scratch/repo_clone/` and
`reports/gha_tracker/share/` hold *dated copies* of the same files and are deliberately not
mirrored — including them would repeat stale rows under a different path.

## What it does

```
python3 tools/sqlite_mirror.py                       # all nine
python3 tools/sqlite_mirror.py --db <path> --max-rows 20
python3 tools/sqlite_mirror.py --out /tmp/mirror
```

Writes two artifacts (by default into `reports/sqlite_mirror/`, which is generated and not
committed):

- `sqlite_mirror.json` — 105 KB for 9 DBs / 31 tables / 287,149 rows
- `sqlite_mirror_summary.md` — one screen per database

Per database: path, size, mtime, `PRAGMA quick_check`, table list.
Per table: column names and types, **exact `COUNT(*)`**, and the **newest N rows**
(default 5) ordered by the most time-like column it can find, falling back to `rowid DESC`.
BLOBs are summarised as `{__bytes__, hex_prefix}` so contents never leak into the document.

### Read-only by construction

Every connection uses a `file:...?mode=ro` URI. The tool cannot modify, vacuum or checkpoint
a database, which matters because it runs against production-ish state that other code is
writing to.

### Size discipline

`coinglass.db` `signals` has 138,652 rows. The mirror samples 5 and reports the exact count,
so the whole document stays at 105 KB and two runs diff cleanly instead of producing a dump
nobody can read.

## What it found immediately

- `quan_engine/data/quan_engine.db` is **0 bytes with no schema** — it exists and is never
  initialised, so readers get an empty result rather than an error.
- Five `meta_strategy` tables are empty: `live_performance`, `walkforward_results`,
  `meta_label_predictions`, `permutation_signals`, `adversarial_compat`. Same failure mode:
  silent emptiness.
- Only `gha_job_tracker.sqlite3` was written today; everything else is 2026-12-05 or older.

## Tests

`tests/test_sqlite_mirror.py` — 16 passed, 1 skipped (the 0-byte DB has no schema to open).
It pins the properties that would make the mirror *lie*:

- counts are `COUNT(*)`, not the sample size;
- the sample is newest-first when a time column exists, `rowid DESC` otherwise;
- a 0-byte database is reported as empty, not fatal; a missing one as `missing`;
- BLOB contents never reach the JSON (asserted by searching the serialised output);
- end-to-end run writes both artifacts **and the database is byte-identical afterwards**
  (this is the read-only guarantee, tested rather than asserted in a docstring);
- every default path still exists, and each opens through `connect_ro`.

Run: `python3 -m pytest tests/test_sqlite_mirror.py -q`
