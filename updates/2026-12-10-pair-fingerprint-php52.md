# pair_fingerprint.php: remove PHP 5.3 short ternary (issue #2083)

## What was broken
`live-monitor/api/pair_fingerprint.php` declares itself PHP 5.2 compatible in
its header, but used the short ternary `?:` (PHP 5.3+) while building the
meme/crypto DB connection:

    $meme_conn = @new mysqli('mysql.50webs.com', 'ejaguiar1_memecoin', getenv('MEMECOIN_DB_PASS') ?: '', 'ejaguiar1_memecoin');

The 50webs host runs PHP 5.2, where `?:` is a parse error, so the entire
endpoint failed to load.

## What changed
Replaced the short ternary with an explicit ternary. The `getenv()` call is
hoisted into `$meme_pass` so it is evaluated only once:

    $meme_pass = getenv('MEMECOIN_DB_PASS');
    $meme_conn = @new mysqli('mysql.50webs.com', 'ejaguiar1_memecoin', ($meme_pass ? $meme_pass : ''), 'ejaguiar1_memecoin');

Semantics are unchanged: `false` / `''` / `'0'` still fall back to `''`.

## How it was verified
- `php -l live-monitor/api/pair_fingerprint.php` -> No syntax errors detected.
- `grep -n '?:'` returns only the header comment line.
- Token scan for other 5.3+ syntax (closures, `[]` array literals, `goto`,
  namespaces, `??`) found none.

## Note (out of scope)
Line 59 still calls `http_response_code(503)`, a PHP 5.4+ function (not
syntax). It only runs on DB-connection failure, but would fatal on PHP 5.2.
Worth a follow-up guard (`function_exists('http_response_code')`).

