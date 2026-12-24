# db-sync: count declined tables in the headline, and log per-table dump seconds

Card Home-92. Two defects in how the export path reports a table it declined, both in the
on-runner export that PR #2709 introduced (branch `fix/db-tmp-script-reaper`).

## What was broken

1. `tools/db_mirror_export.py` refuses a table larger than `DEFAULT_MAX_TABLE_BYTES`
   (256 MB) by appending it to `report["skipped_size"]` and continuing, which is correct -
   the rest of that database still exports. But the status file it writes carried only
   `exported`/`total`/`errors`/`notes`, and the Summary step counts DATABASES. A database
   whose one big table was declined still has a dump, so it counts as exported: the
   headline printed "8/8 exported cleanly" and "db-sync clean: 8/8 databases" for a mirror
   that was missing that table. The loss appeared only as a warning further down.
2. No per-table dump wall time existed, so the next size/time threshold had to be argued
   rather than measured from a run.

## What changed

- `tools/db_mirror_export.py`
  - `main()` collects `declined` (`"<db>.<table>"` per skipped-by-size table, from the same
    list that already produced the note), writes `declined` (count) and `declined_tables`
    into the status file, and appends ", N table(s) declined by size" to its own
    `Total exported:` line.
  - `export_database()` times each table and logs
    `   db.table: N row(s) in X.Ys` instead of `   db.table: N row(s)`.
- `.github/workflows/db-sync-to-mirror.yml` (Summary step)
  - Headline becomes
    `| **Databases** | 8/8 exported, 1 table(s) declined by size |` when a table was
    declined, and keeps `exported cleanly` when none was. Reads the count with
    `s.get('declined')`, so a status file written before this field existed still prints
    the old headline.
  - The exit line becomes `db-sync complete with losses: ...` plus a
    `::warning title=db-sync declined::` naming the tables, instead of `db-sync clean:`.
    The existing `::error::` + `sys.exit(1)` for a partial export is unchanged, and still
    runs before this branch.

Not changed: the 256 MB cap (`DEFAULT_MAX_TABLE_BYTES = 268435456`, surveyed: 477 tables,
58.6 GB, 4 above the cap, `at_filter_log` 131 MB catalogued / 197 MB of text exports fine
today), the per-table continue, and the WAF-412 / FastCGI paths.

## Verification

`python -m pytest tests/test_db_sync_export_budget.py tests/test_db_mirror_export.py -q`
-> 21 passed. The three headline tests run the Summary step's real `<<'PYEOF2'` block
against a status file, so they assert the printed text, not the workflow text:
`test_summary_headline_counts_a_declined_table_and_never_says_cleanly` fails against the
unpatched workflow ("exported cleanly" present), and passes here. Two more tests pin the
unpatched-tool side: per-table seconds in the log line, and `declined` in the status file.
`yaml.safe_load` of the workflow still parses.
