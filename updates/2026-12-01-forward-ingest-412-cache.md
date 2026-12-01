# forward-observations-ingest — HTTP 412 fixed by caching the cohort server-side

**Date:** 2026-12-01
**Workflows:** `.github/workflows/forward-observations-ingest.yml`
**Files:** `scripts/db_read_runner.php`, `tools/db_http_reader.py`

## What was broken

`forward-observations-ingest` had been red at the B3 watchdog since the 50webs
read endpoint was deployed. Every earlier layer was proven working: the endpoint
answers `ping` with HTTP 200, the token authenticates, and a *bad* token gets a
403 from the PHP itself — so the request shape, the deploy path and the
credentials were all fine.

The one remaining failure was on `op=cohort`:

```
forward read endpoint HTTP 412: denied by modsecurity
```

412 is not an error this repo emits. `db_read_runner.php` never sends 412; a
query error goes out as 500 with the MySQL message. So the request was being
killed **in flight, before PHP could respond** — by the front-end WAF, not by the
application.

An earlier attempt reduced `--limit` from 4000 to 200 and changed nothing. That
was the clue: `LIMIT` only caps the rows the join *returns*. The expensive part
is the inner side of the self-join —

```sql
SELECT MIN(id) FROM at_signal_outcomes
WHERE intrabar_resolved_at IS NOT NULL
  AND intrabar_status IN ('TP_HIT','SL_HIT')
GROUP BY symbol, UPPER(direction), DATE(opened_at)
```

— and `LIMIT` does not touch it. The table is keyed on `id`, `symbol`, `outcome`
and `source_system` only (`schema-baseline.sql`): **nothing indexes
`intrabar_status` or `intrabar_resolved_at`**, so that clause scans and groups the
whole `at_signal_outcomes` table on every single call, and only then does the join
start. On a shared host one request cannot finish that, so the WAF terminates it.

Two specific prior misdiagnoses are worth recording, because both cost time:

- `--limit 200` was assumed to reduce the work. It did not.
- The 412 was assumed to be an application response. It could not be — the
  application has no code path that emits 412.

## What changed

**Split the expensive work from the cheap work.**

1. `cohort_refresh` (new op) runs the slow query once and writes the result to
   `.fwd_cohort_cache.json` next to the script, atomically (temp file + `rename()`,
   so a reader never sees a half-written cache). Crucially it returns **metadata
   only** — `{"ok":true,"rows_built":N,"took_ms":M}` — never the rows. The one
   request that may be slow therefore also has a tiny response body, which removes
   the other plausible WAF trigger (an oversized response) at the same time.
2. `cohort` now serves a **paged slice of that cache** (`limit` capped at 2000,
   default 400) and touches no database. Each response is bounded, so no single
   call carries the whole cohort.
3. `cohort_status` (new op) reports cache presence, age, row count and build time
   **without running the query** — so CI can tell "cache cold" from "query broken"
   without re-triggering the failure it is trying to diagnose.

The population is **unchanged**: still deduped to the earliest row per
(symbol, direction, day) via the same `MIN(id)` grouping. This is a delivery
change, not a measurement change — the forward gate must keep measuring what it
measured. `days` is available to bound the scan but defaults to `0` = no window,
so nothing narrows silently.

**Client** (`tools/db_http_reader.py`): `cohort()` now pages (400 rows/request,
stopping on a short page or a reported `total`), and gains `refresh_cohort()` and
`cohort_status()`.

**Workflow:** a new *Warm the server-side cohort cache* step runs between the
deploy and the ingest. It is `continue-on-error: true` on purpose — readers accept
a 24h-old cache, so a transient refresh failure must not discard an otherwise good
run; it logs a loud warning if the cache is cold, because that is the state where
the ingest falls back to the exact call the WAF kills.

## How it was verified

- `php -l scripts/db_read_runner.php` → **No syntax errors detected**.
- Both Python modules compile.
- Class routing and task collection re-checked after the related matrix change
  (see `updates/2026-12-01-predictability-forex-bond.md`).
- **Not verified:** the live end-to-end run. This sandbox has no
  `DB_SCRIPT_TOKEN`, so the cache refresh could not be exercised against the real
  database, and the 412 hypothesis (WAF kills a long request) is supported by
  elimination rather than by a direct capture. The next scheduled run settles it;
  `cohort_status` in its log is the evidence — `build_ms` tells us how long the
  query actually takes, which is the number that was never measured.

## If the refresh itself still 412s

`build_ms` will only appear on success, so absence of a value is itself the
signal. The next step would be to chunk the build: `cohort_refresh` in
`phase=ids` / `phase=rows` mode, reusing the existing `hydrate` op (primary-key
lookups) so that no single request exceeds a few hundred rows. That is deliberately
not built yet — it is more machinery than the evidence currently justifies.
