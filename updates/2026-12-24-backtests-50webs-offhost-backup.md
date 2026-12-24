# `ejaguiar1_backtests` had no off-host copy — now it is dumped daily to GitHub artifacts

**Date:** 2026-12-24
**Workflow:** `.github/workflows/db-backup-email.yml` (FINDTORONTOEVENTS.CA Database Backups)
**New job:** `backup-backtests-50webs`
**Tools:** `tools/godaddy_db_dump.py` (extended), `tools/db_dump_restore_check.py` (new)
**Tests:** `tests/test_db_dump_backtests.py` (27 offline tests)

## What was broken

`ejaguiar1_backtests` lives on `mysql.50webs.com` and holds ~27 GB: 17 small tables plus
`bt_backtest_trades` at **34,619,507 rows / 27.2 GB data + 2.8 GB index**. The only existing copy
was the 5.0 GB `mysqlbackup` archive **on the same 50webs host**, so a 50webs disk failure would
have destroyed the database and its backup at once. The existing `backup` job in this workflow only
covers the nine GoDaddy cPanel databases, and its `GODADDY_DB_*` credentials do not reach 50webs.

## What changed

1. **New job `backup-backtests-50webs`** on the existing `[self-hosted, gx10]` runner, separate from
   `backup` because it targets a different server with a per-database account and needs far longer
   than that job's 45-minute timeout. Credentials come from the repo's existing
   `BACKTESTS_DB_PASS` / `DB_PASS_BACKTESTS` / `BACKTESTS_DB_USER` secrets; no new secret path,
   and no credential is ever printed (`probe_creds.py` prints only `candidates=N
   password_accepted=True/False`).

2. **`tools/godaddy_db_dump.py` extended** with `--user` / `--password-env`, `--per-table`,
   `--tables`, `--exclude-tables`, `--shard-tables` / `--shard-rows`, `--min-free-mb`, and an
   always-written `<outdir>/_manifest.json` recording per table (or per shard) the exact row count,
   column count, file, byte size and sha256. The row count is what makes a dump verifiable without
   loading it.

3. **`tools/db_dump_restore_check.py`** — a dump that is never loaded is a file, not a backup. This
   tool loads one table for real into a throwaway `mysql:8.0` container (`docker exec` only, no
   published port, per-run generated root password) and compares row *and* column counts against
   the manifest, then reconciles **every** dumped table's row count against the live source. The
   reconcile step is the only check that catches a dump that stopped early, and it is what covers
   `bt_backtest_trades`, which cannot be loaded onto a runner with ~8 GB free.

## Two failure modes that had to be fixed first

- **A full disk produced a fake backup.** During the first real attempt the gx10 runner's `/` was
  99 % full; the dump died at 124,604,416 bytes with `OSError: [Errno 28] No space left on device`,
  leaving a **0-byte `_manifest.json`** next to a truncated `.sql.gz` and a traceback. Now:
  - `dump_db` aborts a table with `RuntimeError("out of space: …")` when the filesystem drops below
    `--min-free-mb` (default 512 MB), naming the table and the rows written;
  - a partially written dump file is deleted rather than left behind (`_discard`), because a
    truncated `.sql.gz` restores as a silently short table;
  - a failure to write the manifest is reported as `::error`, instead of dying in a traceback;
  - the job additionally refuses to start below 6144 MB free.

- **One file for the big table needed more space than the runner ever has.** 34.6M rows compress
  ~12.9x, so a single table file is ~1.7 GiB, and the dump+verify path needs it plus scratch.
  `bt_backtest_trades` is now written as **primary-key keyset shards of 2,000,000 rows** into
  `backtests_big/ejaguiar1_backtests__bt_backtest_trades/`, ~100 MB each: the peak requirement is
  one shard, a full disk costs one shard instead of the whole backup, and each shard is a
  self-contained file (the `CREATE TABLE` appears exactly once, in shard 001). The verifier sums the
  shards to reconcile the logical table, and refuses to "restore-prove" a single shard because the
  shard's row count says nothing about the table's.

## Verification

All of the following ran against the real server from gx10, with the real credentials, on 2026-12-24:

- **Small tables:** `ejaguiar1_backtests: 17 table(s), 10822 rows, 0.4 MB (2s)`.
- **Restore:** `RESTORE OK: ejaguiar1_backtests.pattern_trials — 3644 rows match the dump manifest`,
  plus a column-count match, loaded into the scratch container.
- **Reconcile:** `COUNTS OK: all 10822 dumped rows reconcile with the source`.
- **Sharded big table:** 20 shards (19 x 2,000,000 rows + a 585,709-row tail), **38,585,709 rows**,
  2,912 MB of gzip, **3,215 s (54 min)**, `EXPORTED 1/1 databases`, exit 0. The dumper then wrote a
  21st file header, found no rows past the last key, discarded it and said so
  (`::warning title=Removed partial dump::bt_backtest_trades.part021.sql.gz`) — the loop terminates on
  an empty shard by design, and a 0-row shard never survives.
- **Row counts reconcile to the source:** `COUNTS OK: all 38596531 dumped rows reconcile with the
  source`, with `bt_backtest_trades dump 38585709 / source 38585709 / +0 rows since the dump`. That
  is the check that catches a dump stopping early; it compares every shard's summed count to the
  live `COUNT(*)`.
- **Shard integrity:** completed shards pass `gzip -t` and end with
  `-- end table \`bt_backtest_trades\` shard N rows=2000000`, so each is a bounded, complete shard
  rather than a truncated file. Shard headers show keyset pagination working across id gaps
  (`shard 15: id > 30016966` after `shard 14` ended at 28,000,000 — the table has 47,253 missing ids).
- **Offline tests:** `python -m pytest tests/test_db_dump_backtests.py -q` → 27 passed. They pin the
  manifest contents, the out-of-space abort (and that no partial file survives it), the
  partial-dump removal, shard boundaries (no overshoot past `--shard-rows`), the single-`DROP TABLE`
  rule, refusal to shard a table without a primary key, shard summation in the reconcile, and all
  four reconcile verdicts (growth, dump-is-short, source-lost-rows, the 2 %+1000 allowance).

## Storage cost and one accepted risk

Artifacts are retained 14 days. Measured: **2,912 MB (2.84 GiB)** of gzipped shards for the big table
plus 0.4 MB of small tables, so steady state is ~40 GB of artifact storage at a daily cadence.
**The repository is public and artifact storage for public repositories is not billed** (GitHub Free
includes 500 MB only for private-repo artifacts; public repos are free), so this adds no cost. The
accepted risk is the flip side of that: **anyone who can read the public repository can download
these artifacts**, and they contain the full contents of `ejaguiar1_backtests`. That was judged
acceptable because the database is research output (backtest runs, pattern trials, ML metrics), not
customer or credential data — the dump contains no `mysql.user` rows and no credentials. If that
judgement changes, point the job at a private bucket instead; the job's only coupling to GitHub
storage is the two `upload-artifact` steps.

Two costs that are easy to overlook: `upload-artifact` always zip-compresses, so the stored artifact
is a zip of already-gzipped shards — no size win, real CPU on a 2.9 GB payload, which is part of why
the ceiling is 150 minutes against 54 minutes of dumping; and because `RUNNER_TEMP` on gx10 sits on a
99 %-full `/`, the preflight picks `/dev/shm` instead — the dump occupies **RAM (tmpfs), not disk**,
for its lifetime. Both fit the host (61 GB tmpfs, 121 GB RAM, ~77 GB available) but neither is free.

## The numbers move: this table is live

`bt_backtest_trades` was **34,619,507 rows** when this change was first measured and **38,585,709**
when the sharded run completed — ~4M rows in 4.5 hours, because the backtest jobs append to it
continuously. So:

- the shard count is **not** fixed at 18 (or 20): it is `ceil(rows / 2,000,000)`, and the tail shard
  carries the remainder;
- 2.9 GB is a **floor**, not a constant — the preflight's `NEED_MB=6144` is deliberate headroom
  (~2x), and should be raised rather than lowered if the job starts failing the space check;
- the 150-minute ceiling is ~2.8x the measured 54 minutes, which absorbs growth *and* a loaded host.

A dump that silently captured "only" 34.6M rows would still be a valid backup of those rows; what it
must never do is claim completeness it does not have. That is what the reconcile step exists to
prevent, and it compared the shard sum against a live `COUNT(*)` after the run — not against a number
written into this document.

## Known limitation

`workflow_dispatch` is only exposed for a workflow file that exists on the default branch, so the new
job cannot be dispatched from its pull request without merging it. The proof for this change is the
rehearsal above (real dump, real restore, real row-count reconcile, exit 0 on gx10), not a green
Actions run of the new job.
