# DB sync: refuse an oversized table instead of stalling the vhost

Board card `Home-69`: why does `findtorontoevents.ca` answer `mod_fcgid` 500 on PHP
requests while `tdotevent.ca` on the same server keeps serving? Answer: **one table
whose whole dump cannot fit one request holds a PHP child past the host's FastCGI
timeout, and Apache then answers 500 to every PHP request on the vhost until the pool
reaps it.** The export re-sent that table in every retry pass, so our own sync kept
re-arming it. This change makes the runner refuse a table too large for one request,
and makes the client stop retrying a refusal.

## What was broken

Run [`51650070462`](https://github.com/eltonaguiar/findtorontoevents_antigravity/actions/runs/51650070462)
inside one export window (`_diag/Worker_20261224-190910-utc.log`):

| Evidence | Reading |
|---|---|
| 177 table requests in the first ~20 s, ~8.8 req/s, zero 500s | request rate is not what breaks it |
| first 500 at 19:10:28 on `***_stocks.at_local_picks` | the break opens on one table |
| every request 500 afterwards, `retrying it after 15s` ×20, `cap 300s` ×2 | the client re-sent that table in each pass |
| a 500 window on the same host with no workflow traffic (19:57:44 200 → 19:58:08/29/56 500 → 20:00 200) | the failure is internal to the vhost, not caused by request volume |
| low-rate probe from gx10: 20 samples at one request per 3 s all 200, first 412 at sample 21, 62 s block, **0 × 5xx** | no 500 is reproducible at any low rate |

Mechanism: `_export_one_table()` dumped the whole table server-side under
`@set_time_limit(600)` / `memory_limit 2048M`. `at_local_picks` is ~76M rows; its dump
outlives mod_fcgid's IO/busy timeout, Apache kills the child, and every PHP request on
the vhost gets the 1035-byte `mod_fcgid: error reading data from FastCGI server` page
until the pool recycles (31 s – 3 min measured). The client could not tell that answer
apart from a broken response, so it retried the same table — nine times in that run.

Pacing cannot fix a per-request size/timeout problem, which is why `MAX_WORKERS` was
already 1-2 and the ladder already grew to 1800 s.

## What changed

**`scripts/db_export_runner.php`** (PHP 5.2 only — no short arrays, closures or `??`)

- `EXPORT_MAX_TABLE_BYTES` (default 256 MB, overridable) with the rationale inline and
  the measurements it rests on (see "Guard ceiling" below). A chunked export is not an
  alternative: the client ceiling is 2 GB SQL / 80 MB gz per response, so paginating
  76M rows over HTTP is not an export.
- `_export_too_large($link, $table)`: `SHOW TABLE STATUS LIKE '<escaped>'`, columns read
  BY NAME via `mysql_field_name()` (MySQL decides their order), `Data_length +
  Index_length` against the limit. Any unreadable stat returns `''` — an unknown size
  never blocks an export that would have worked.
- Called at the top of `_export_one_table()`, before `tempnam`: a refused table costs
  one cheap catalogue query instead of the stall. The message names the size, the row
  estimate, the limit, and why it is skipped rather than retried.

**`.github/workflows/db-sync-to-mirror.yml`**

- `_fetch_table()`: a 200 whose body carries `errors` and no dump is surfaced as
  `runner refused: <reason>` (the `<db>.<table>: ` prefix stripped, `; `-joined, two
  errors max) instead of the old bare `not in response ([])`.
- the wave loop treats `runner refused: ` as **final from the first answer**: the table
  never enters `failed`, so it is never retried, never deferred, never retryable, and it
  clears `host_refused` (a 200 came from a served PHP child). Named `declined_here`,
  because the pass already uses `refused` for its per-wave 5xx count.
- `declined` (keyed by `<db>.<table>`, so a deferred re-run replaces its entry) is
  reported three ways: a line next to the database's own summary, an
  `::warning title=db-sync oversized table` per table, and a `::warning` from the
  `always()` Summary step **before** the red-run branch.
- A refusal no longer fails the run. It is a declared limit, so `errors` stays untouched
  and the run stays green; the mirror keeps its earlier copy of that table, which the
  warning names. A run that stayed red every day could not be fixed by anyone and would
  teach the next reader to ignore the alert.
- The `always()` Summary headline names the loss: `N/M exported cleanly, K oversized
  table(s) declined`, because `exported` counts *databases* and a database that lost its
  one big table otherwise still read as fully exported.
- `table_secs` prints `<db>.<table>: N.N MB SQL in N.Ns` for every table it lands at
  1 MB or more. The byte ceiling is compared against a catalogue **estimate**, so the
  only way to set the next number from evidence is to print what each table cost.

## How it was verified

- `python -m pytest tests/test_db_sync_export_heal.py tests/test_db_export_runner_modes.py tests/test_db_sync_export_budget.py -q`
  → **27 passed, 8 skipped** (the 8 skips are the runner tests that need `php`, absent
  on Windows). `test_db_sync_export_budget.py` is 17/17, including
  `test_full_export_writes_every_database_and_keeps_table_order` — the guard adds no
  request per table.
- The same three files on **gx10**: `tests/test_db_export_runner_modes.py` → **11 passed**
  (that run is what executes the PHP; Windows skips it).
- `tests/test_db_sync_declined_and_timing.py` (3 tests) drives the real export block with
  one 2 MB table and asserts exactly one timing line lands, and drives the real Summary
  block to assert a declined table appears in the headline while a clean run's headline
  is byte-identical to before.
- Six db-sync suites together
  (`test_db_sync_export_heal`, `test_db_sync_export_budget`, `test_db_export_runner_modes`,
  `test_db_sync_declined_and_timing`, `test_db_sync_fastcgi_outage_wait`,
  `test_db_sync_apply_errors_gate`) on the rebased tree: **54 passed, 8 skipped** on
  Windows; the same tree on **gx10** with PHP 8.3.6 and Python 3.12: **62 passed, 0
  failed** with `php -l` clean, so the runner really answers a 200 with the size refusal
  and the client really reports it once and stops.
- The three runner/client tests from the guard itself: `test_an_oversized_table_is_refused_before_any_dump`
  (no dump attempted, message carries `4608 MB` / `76123456 rows`),
  `test_a_table_under_the_limit_is_still_dumped`, and
  `test_the_client_reports_a_runner_refusal_instead_of_retrying_it` (one request to the
  oversized table, status stays `exported == total`, the table listed in `declined`).

## Guard ceiling: measured, not assumed

`Data_length + Index_length` over all 477 `ejaguiar1_stocks` tables (58.6 GB total, read
with `pymysql` from the Windows box on 2026-12-24):

| Table | Rows | Catalogue MB |
|---|---|---|
| `bt_backtest_trades` | 27,226,215 | 31,485.8 |
| `at_local_picks` | 76,333,814 | 24,854.0 |
| `crypto_ohlcv` | 2,263,427 | 407.5 |
| `at_raw_picks` | 142,183 | 293.9 |
| `trading_picks_v2` | 141,985 | 222.9 |
| `trading_picks` | 171,069 | 199.5 |
| `at_raw_picks_kimi_archive_2026_06_05` | 74,291 | 162.8 |
| `at_filter_log` | 1,207,418 | 131.3 |

Refusal counts: 64 MB → 11 of 477, 128 → 8, 192 → 6, **256 → 4**, 320 → 3, 512 → 2.

The catalogue is an InnoDB estimate that under-reads, by up to 10x in this database
(`at_filter_log`: 131.3 MB catalogued, **196.9 MB of dump text**, 1.21M rows;
`at_discord_notifications`: 5.4 MB catalogued and 4,637 estimated rows, but 44,556 real
rows and 53.1 MB of text). So 256 MB of catalogue is roughly 320-500 MB of text: the
guard's number and the export's cost are not the same quantity.

Two facts fix the value:

- **Any ceiling below 131.4 MB is falsified by observation.** `at_filter_log` lands in
  every healthy run. It is 54 % of the 365.7 MB the stocks phase moves in 198 s, so it
  costs ~100-110 s of wall time and the host serves it - which also proves the effective
  per-request tolerance is at least ~110 s, i.e. the 500 was never a plain timeout and
  tightening `FcgidIOTimeout` would have cut a healthy 197 MB export off.
- **The untested band is 199.5-222.9 MB.** The 79 tables that land are alphabetically the
  first 79 up to `at_local_picks_pnl_bak_20261128`; `at_local_picks` is next and is the
  one that 500s, so no run has ever got past it. 256 MB admits `trading_picks` and
  `trading_picks_v2` on no evidence.

256 MB stands: it refuses exactly the four tables that cannot fit any per-request budget
and keeps a two-table residual risk that one run will settle. Cost if too high: another
vhost outage of 31 s - 3 min. Cost of 160 MB (`167772160`): two mirror copies go stale on
a guess. Cost of 64 MB: `at_filter_log`, which syncs fine today, goes stale permanently.
The next threshold should be chosen from the timing lines this change now prints.
- `yaml.safe_load` parses the workflow; CRLF preserved (`grep -c $'\r'` == `wc -l` on
  all three files).

## What this does not fix

A 500 window can still open from something else on the host (pool recycling, a stale
php-cgi child, log rotation, cron). No client-side change can reach that, and the host
will not provide logs; a host ticket was written but not sent. The next instance of this
symptom should be read from the `_diag` log first: if the first 500 follows a request to
a multi-GB table, the guard is what stops it recurring.
