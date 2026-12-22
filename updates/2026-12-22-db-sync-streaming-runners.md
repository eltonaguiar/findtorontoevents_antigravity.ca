# 2026-12-22 — db-sync: streaming both runners instead of holding whole databases in PHP

## What the credentials fix exposed

With `FINDTORONTOEVENTS_DB_CREDENTIALS` set, run 51099469547 exported 7 of 8 databases — the
credential wall was gone. Two databases still failed, and neither failure was about credentials:

```
# export side (50webs, /home/www/findtorontoevents.ca/db_export_tmp.php)
<b>Fatal error</b>: Allowed memory size of 536870912 bytes exhausted (tried to allocate 1041928
bytes)  -> ejaguiar1_stocks

# import side (GoDaddy, torontoevent.net)
Importing ***_favcreators (25558.0 KB)...
 Attempt 1/2/3 failed: HTTP Error 500: Internal Server Error
```

## Why they failed

**Export.** The runner built the entire dump as a PHP string, then made a second copy in
`gzencode()` and a third in `base64_encode()`. Three copies of a large database inside a 512 MB
ceiling: fine for `news` (0.5 MB) and `tvmoviestrailers` (2.6 MB), fatal for `stocks`.

**Import.** `base64_decode()` → `gzdecode()` → `explode("\n")` on the whole dump, then
`file_put_contents()` of the result: again several simultaneous copies. A 25 MB `.b64gz` is
~100 MB of SQL, which the GoDaddy PHP 8.3 process could not hold, so the request 500'd before
any error could be reported.

## Changes

`scripts/db_export_runner.php`
- Dumps to a temp **file**, never to a string: `mysqldump ... > file` when `exec` is available,
  otherwise a `mysql_unbuffered_query()` row loop that writes straight to the file (the old
  `mysql_query()` buffered every row of every table).
- Compresses by streaming the SQL file into `gzopen(..., 'wb9')` in 1 MB slices, then base64s the
  gzip in 3 MB slices (a multiple of 3, so concatenation is valid).
- Refuses a gzip above 80 MB with a named error instead of dying on an unexplained OOM.
- Still PHP 5.2 compatible: no closures, no short array syntax.

`scripts/db_import_runner.php`
- Streams base64 → `.gz` in 3 MB slices (file mode reads the uploaded `.b64gz` directly; it no
  longer loads it into a string first, which was the bulk of the 25 MB).
- Streams gunzip → `.sql` line by line with `gzgets`, applying the MySQL-8 → MariaDB collation
  rewrite and dropping dump-tool chatter per line.
- Hands the resulting file to the existing `mysql` CLI path, so the import itself is already
  file-based and memory-flat.
- The PDO fallback now refuses SQL over 64 MB with an explicit message rather than attempting an
  in-memory import that cannot fit.
- Deletes the streamed SQL only after a successful CLI import, so the fallback still has it.

## Verification

- Brace/paren balance checked on both files (import 49/49, 235/235; export 36/36, 174/174).
- No PHP binary on this host, so the real syntax check is the next workflow run: a parse error
  surfaces immediately as a PHP fatal in the same step.
- Success criterion is unchanged and strict: `Synced: 8 databases`, exit 0.

## If it still fails

The next log line will name the reason. The two most likely are `mysqldump` missing on 50webs
(then the unbuffered `mysql_*` path runs) and the GoDaddy `mysql` CLI being absent (then PDO is
used for databases under 64 MB and the large one reports "only the mysql CLI can stream it").
