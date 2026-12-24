<?php
/**
 * db_export_runner.php
 * Server-side DB export helper — deployed temporarily by GitHub Actions.
 * PHP 5.2 compatible (runs on 50webs shared hosting).
 *
 * Placeholders replaced at deploy time by the workflow:
 *   Token placeholder → actual secret token (replaced at deploy time)
 *   array(); // EXPORT_DB_CRED_MAP  → array('db' => array('user','pass'), ...)
 *
 * Three request modes:
 *   GET ?token=SECRET&db=__ping__                       health check
 *   GET ?token=SECRET&db=<db>&list_tables=1             table names of one database
 *   GET ?token=SECRET&db=<db>&table=<table>             one table, dumped and gzipped
 *   GET ?token=SECRET&db=<db>                           whole database (legacy)
 *   GET ?token=SECRET&db=ALL                            every database (legacy)
 *
 * The table modes exist because a whole-database response is one JSON body that
 * holds the SQL, its gzip and its base64 at once: `ejaguiar1_stocks` exceeded the
 * host's 2 GB ceiling that way on every attempt and the sync lost the database
 * outright. One table per request keeps each response small, and the runner
 * reassembles nothing — the client does, where memory is free.
 */

// -- Authentication --
$expected_token = 'EXPORT_TOKEN_PLACEHOLDER';
$provided_token = isset($_GET['token']) ? $_GET['token'] : '';

if ($expected_token === '' || substr($expected_token, 0, 7) === 'EXPORT_' || !_safe_str_equals($expected_token, $provided_token)) {
    header('HTTP/1.1 403 Forbidden');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

// -- Extend execution time and memory --
@set_time_limit(600);
@ini_set('max_execution_time', '600');
// The export holds several copies of the dump at peak (raw string, gzencode, base64, json_encode).
// A 128M ceiling dies on any real database, so raise it and free each copy as soon as it is consumed.
// 2026-12-22: 512M was not enough for ejaguiar1_stocks even with the dump streamed to disk -
// the gzip and base64 copies of a large database still live in memory together. Ask for 2G;
// the host caps it if it disagrees, and the per-DB error message says so either way.
@ini_set('memory_limit', '2048M');

// 2026-12-24: one table is not obliged to be dumpable inside one request. The measured
// failure (run 51650070462): `at_local_picks` is ~76M rows, so its dump runs for many
// minutes against a 600 s set_time_limit, mod_fcgid's own IO/busy timeout kills the
// child, and Apache answers 1035 bytes of "mod_fcgid: error reading data from FastCGI
// server" to EVERY PHP request on the vhost until the pool reaps it. The client then
// re-sent the same table in the next pass and armed the stall again: 9 attempts in one
// run, 367.4 MB of SQL dumped per attempt, 79 of 477 stocks tables exported, and the
// vhost refused every PHP request for minutes at a time. Volume was never the trigger -
// the same runner served 177 table requests in 20 s (~9 req/s) with zero 500s right
// before that table, and the refused interval ran at <1 req/s. So refuse an oversized
// table up front, from its own catalogue size, BEFORE any temp file, mysqldump process
// or PHP child is held. The client reports it as a per-table error and does not retry
// it, the rest of the database keeps exporting at full speed, and the loss is visible
// in the run instead of looking like an outage. Unknown size (no SHOW TABLE STATUS
// privilege, or nothing answered) falls through to the normal path rather than guessing.
//
// The ceiling is compared against the CATALOGUE size (Data_length + Index_length) but
// the timeout is spent dumping TEXT, which runs ~1.2-1.5x that (at_filter_log: 131.3 MB
// catalogue, 196.9 MB of dump text, 1.2M rows). Measured 2026-12-24 over all 477 stocks
// tables: 2 giants at 24.9 GB / 31.5 GB, then 407.5 MB, 293.9 MB, then a 64-256 MB band
// of 7 tables whose largest is 222.9 MB. The only per-table TOLERANCE evidence is
// positive - at_filter_log (131.3 MB catalogue) lands in every run - because no run has
// ever got past at_local_picks, so nothing in the 199-223 MB band has been tested in a
// healthy pool. That makes any ceiling below 131.4 MB falsified by observation. 256 MB
// refuses 4 of 477 tables (both giants plus the 407 MB and 294 MB ones) and leaves two
// untested ones admitted; 160 MB (167772160) would refuse those two as well and keep
// every proven-good table. The value below is the conservative choice pending that call.
if (!defined('EXPORT_MAX_TABLE_BYTES')) {
    define('EXPORT_MAX_TABLE_BYTES', 268435456); // 256 MB, provisional - see the note above
}

// -- FastCGI keepalive --
// Measured 2026-12-24 (run 51656031176): the table `ejaguiar1_stocks.at_local_picks`
// began at 19:50:15 and returned HTTP 500 at 19:51:00 - 44.7 s later. The body was
// Apache's "mod_fcgid: error reading data from FastCGI server", not a PHP error, which
// means FcgidIOTimeout (40 s on this host) killed the child while it was still dumping:
// this script wrote NOTHING to the response until the whole dump was built, so a table
// taking longer than the IO timeout could never succeed, no matter the CPU. Killing one
// child also took the vhost down with it - /fc/api/ping.php answered 500 for 5m44s
// (19:53:26-19:59:10) on a vhost whose other properties stayed healthy.
//
// The fix is to speak while working. A few KB of whitespace every 5 s resets the IO
// timeout, and whitespace ahead of a JSON body is still valid JSON, so every client
// (json.loads, PHP json_decode) is unaffected. Nothing else about the response changes.
$_ka_last = 0.0;
$_ka_on = false;

function _ka_begin() {
    global $_ka_on;
    if ($_ka_on) { return; }
    $_ka_on = true;
    // The padding must reach the FastCGI socket, not sit in a PHP or zlib buffer.
    @ini_set('zlib.output_compression', '0');
    @ini_set('output_buffering', '0');
    @ini_set('implicit_flush', '1');
    while (ob_get_level() > 0) { @ob_end_flush(); }
    @ob_implicit_flush(true);
    // Buffering must also be off at the web server, or Apache holds the padding until
    // the response ends and the timeout fires anyway.
    header('Content-Type: application/json');
    header('X-Accel-Buffering: no');
    @flush();
}

function _ka_tick() {
    global $_ka_last;
    $now = microtime(true);
    if ($_ka_last === 0.0) { $_ka_last = $now; return; }
    // 5 s, not 20: the timeout is 40 s, and a single gzip or base64 slice of a large
    // table can run for seconds between two ticks.
    if ($now - $_ka_last < 5.0) { return; }
    $_ka_last = $now;
    echo str_repeat(' ', 4096);
    @ob_flush();
    @flush();
}

// -- Config --
$db_host = 'localhost';

// Per-database credentials — injected by workflow at deploy time
$db_credentials_map = array(); // EXPORT_DB_CRED_MAP

// Fallback credentials
$db_user_default = 'ejaguiar1';
$db_pass_default = '';

$all_databases = array(
    'ejaguiar1_deals',
    'ejaguiar1_events',
    'ejaguiar1_favcreators',
    'ejaguiar1_memecoin',
    'ejaguiar1_news',
    'ejaguiar1_sportsbet',
    'ejaguiar1_stocks',
    'ejaguiar1_tvmoviestrailers'
);

$requested_db = isset($_GET['db']) ? $_GET['db'] : 'ALL';
$requested_table = isset($_GET['table']) ? $_GET['table'] : '';
// `list_tables=0` must not be read as "yes": the client sends the flag only when it
// wants a listing, but a manual probe with =0 reads better as the legacy dump.
$want_list = isset($_GET['list_tables']) && $_GET['list_tables'] !== '' && $_GET['list_tables'] !== '0';

// Health-check
if ($requested_db === '__ping__') {
    header('Content-Type: application/json');
    echo json_encode(array('status' => 'ok', 'ping' => true, 'timestamp' => date('c')));
    exit;
}

if ($requested_db === 'ALL') {
    $databases_to_export = $all_databases;
} else {
    $databases_to_export = array($requested_db);
}

// -- Detect disabled functions once --
$_disabled_raw = explode(',', ini_get('disable_functions'));
$_disabled_fns = array();
foreach ($_disabled_raw as $_dfn) {
    $_disabled_fns[] = trim($_dfn);
}
$_exec_available = function_exists('exec') && !in_array('exec', $_disabled_fns);

// -- Export --
$results = array();
$errors  = array();

if ($want_list) {
    // One SHOW TABLES per database. No dump is built here: the client uses this only
    // to learn the table names it will then request one at a time.
    foreach ($databases_to_export as $dbname) {
        $results[$dbname] = array();
        if (!preg_match('/^[a-zA-Z0-9_]+$/', $dbname)) {
            $errors[] = 'Invalid database name: ' . $dbname;
            continue;
        }
        $conn = _export_connect($dbname, $db_credentials_map, $db_user_default, $db_pass_default, $db_host);
        if (isset($conn['error'])) {
            $errors[] = $dbname . ': list failed: ' . $conn['error'];
            continue;
        }
        $link = $conn['link'];
        $names = _export_table_names($link, $dbname);
        mysql_close($link);
        if (is_string($names)) {
            $errors[] = $dbname . ': list failed: ' . $names;
            continue;
        }
        foreach ($names as $t) {
            $results[$dbname][] = array('name' => $t);
        }
    }
    _export_respond($results, $errors);
}

if ($requested_table !== '') {
    // One table per response, keyed "<db>.<table>" — the key the client reassembles on.
    // A table dump is the slow path (dump, gzip, base64), so it needs the keepalive.
    _ka_begin();
    if (!preg_match('/^[a-zA-Z0-9_]+$/', $requested_table)) {
        $errors[] = 'Invalid table name: ' . $requested_table;
        _export_respond($results, $errors);
    }
    foreach ($databases_to_export as $dbname) {
        $key = $dbname . '.' . $requested_table;
        if (!preg_match('/^[a-zA-Z0-9_]+$/', $dbname)) {
            $errors[] = 'Invalid database name: ' . $dbname;
            continue;
        }
        $cred = isset($db_credentials_map[$dbname])
            ? $db_credentials_map[$dbname]
            : array($db_user_default, $db_pass_default);
        $conn = _export_connect($dbname, $db_credentials_map, $db_user_default, $db_pass_default, $db_host);
        if (isset($conn['error'])) {
            $errors[] = $key . ': ' . $conn['error'];
            continue;
        }
        $link = $conn['link'];
        $dump = _export_one_table($link, $dbname, $requested_table, $cred, $db_host, $_exec_available);
        mysql_close($link);
        if (isset($dump['error'])) {
            $errors[] = $key . ': ' . $dump['error'];
            continue;
        }
        $results[$key] = $dump['b64'];
    }
    _export_respond($results, $errors);
}

// Legacy whole-database mode is the slowest path of all: same keepalive reasoning.
_ka_begin();

foreach ($databases_to_export as $dbname) {
    // 600 s, not 120: a single database may still be dumped whole here (legacy mode),
    // and the loop-wide 120 s aborted any database whose dump ran longer, then the
    // client retried it from scratch.
    @set_time_limit(600);

    if (!preg_match('/^[a-zA-Z0-9_]+$/', $dbname)) {
        $errors[] = 'Invalid database name: ' . $dbname;
        continue;
    }

    // Resolve per-DB credentials
    $cred = isset($db_credentials_map[$dbname])
        ? $db_credentials_map[$dbname]
        : array($db_user_default, $db_pass_default);
    $db_user = $cred[0];
    $db_pass = $cred[1];
    // Per-DB host override: a credential entry may be array(user, pass, host)
    // for databases that do not live on this web host (e.g. a GoDaddy MySQL).
    $db_host_for_db = (isset($cred[2]) && $cred[2] !== '') ? $cred[2] : $db_host;

    // Build the dump on disk, never as a PHP string.
    // 2026-12-22: stocks died with "Allowed memory size of 536870912 bytes exhausted" because
    // the old path held the raw SQL, the gzencode copy AND the base64 copy at once. Streaming
    // through temp files keeps peak memory at one 1 MB slice regardless of database size.
    $tmp_gz  = tempnam(sys_get_temp_dir(), 'exp_gz_');
    $tmp_sql = tempnam(sys_get_temp_dir(), 'exp_sql_');

    // Connect first so a credential or grant problem is reported as itself, not as an
    // empty dump.
    $conn = _export_connect($dbname, $db_credentials_map, $db_user_default, $db_pass_default, $db_host_for_db);
    if (isset($conn['error'])) {
        $errors[] = $conn['error'];
        @unlink($tmp_gz); @unlink($tmp_sql);
        continue;
    }
    $link = $conn['link'];
    $sql_path = _export_mysqldump($db_host_for_db, $db_user, $db_pass, $dbname, '', $tmp_sql, $_exec_available);
    if ($sql_path === null) {
        $sql_path = _export_php_dump($link, $dbname, '', $tmp_sql);
    }
    mysql_close($link);
    if ($sql_path === null) {
        $errors[] = 'Empty dump for ' . $dbname . ': neither mysqldump nor the mysql_* fallback produced SQL';
        @unlink($tmp_gz); @unlink($tmp_sql);
        continue;
    }

    $b64 = _export_b64_gz($sql_path, $tmp_gz);
    @unlink($sql_path);
    if (isset($b64['error'])) {
        $errors[] = $dbname . ': ' . $b64['error'];
        @unlink($tmp_gz);
        continue;
    }
    @unlink($tmp_gz);
    $results[$dbname] = $b64['b64'];
}

_export_respond($results, $errors);

// -- Helpers --

/**
 * Print the JSON envelope and exit. `exported` lists the databases that produced a
 * payload (a table key `<db>.<table>` counts for its database), so a caller can tell
 * "8 asked, 6 answered" from the body alone.
 */
function _export_respond($results, $errors) {
    $exported = array();
    foreach ($results as $key => $value) {
        if ($value === '' || $value === null || $value === array()) {
            continue;
        }
        $dbname = strpos($key, '.') === false ? $key : substr($key, 0, strpos($key, '.'));
        if (!in_array($dbname, $exported)) {
            $exported[] = $dbname;
        }
    }
    // _ka_begin() already sent this header, and the keepalive padding means headers are
    // sent by the time a slow table responds - re-sending would emit a "headers already
    // sent" warning INTO the JSON body and break every client's parse.
    if (!headers_sent()) {
        header('Content-Type: application/json');
    }
    // An empty PHP array encodes as `[]`, and every client calls `.get()` on `dumps`:
    // an empty result must be `{}` or the answer is a crash in the consumer, not a
    // clean "nothing exported".
    echo json_encode(array(
        'status'    => (count($errors) === 0) ? 'ok' : 'partial',
        'exported'  => $exported,
        'errors'    => $errors,
        'dumps'     => (count($results) === 0) ? new stdClass() : $results,
        'timestamp' => date('c')
    ));
    exit;
}

/**
 * Resolve credentials for one database and connect.
 * Returns array('link' => resource) or array('error' => 'message').
 */
function _export_connect($dbname, $credentials_map, $user_default, $pass_default, $host_default) {
    $cred = isset($credentials_map[$dbname]) ? $credentials_map[$dbname] : array($user_default, $pass_default);
    $user = $cred[0];
    $pass = $cred[1];
    $host = (isset($cred[2]) && $cred[2] !== '') ? $cred[2] : $host_default;
    if (!function_exists('mysql_connect')) {
        return array('error' => 'the mysql_* extension is not available on this host');
    }
    $link = @mysql_connect($host, $user, $pass);
    if (!$link) {
        return array('error' => 'Connect failed for ' . $dbname . ' at ' . $host . ': ' . mysql_error());
    }
    if (!@mysql_select_db($dbname, $link)) {
        $msg = 'Select DB failed for ' . $dbname . ': ' . mysql_error($link);
        mysql_close($link);
        return array('error' => $msg);
    }
    return array('link' => $link);
}

/** Table names of one database, or an error string. */
function _export_table_names($link, $dbname) {
    $tables_result = @mysql_query('SHOW TABLES', $link);
    if (!$tables_result) {
        return mysql_error($link);
    }
    $names = array();
    while ($trow = mysql_fetch_row($tables_result)) {
        $names[] = $trow[0];
    }
    mysql_free_result($tables_result);
    return $names;
}

/**
 * Run a shell command to completion while keeping the FastCGI child alive.
 *
 * exec() blocks with no output, so a dump slower than FcgidIOTimeout (40 s) is killed
 * by the host mid-flight - exactly what happened to `ejaguiar1_stocks.at_local_picks`
 * on 2026-12-24. proc_open() lets us poll and tick instead. Returns true when the
 * command started; its exit status is not inspected (a partial file is judged by size
 * by the caller, which is the contract mysqldump already had here).
 */
function _export_run_keepalive($cmd) {
    if (!function_exists('proc_open')) {
        @exec($cmd);
        return true;
    }
    $spec = array(
        0 => array('file', '/dev/null', 'r'),
        1 => array('file', '/dev/null', 'w'),
        2 => array('file', '/dev/null', 'w'),
    );
    $pipes = array();
    $proc = @proc_open($cmd, $spec, $pipes);
    if (!is_resource($proc)) {
        // proc_open refused (disabled on some shared hosts): fall back to the blocking
        // form rather than losing the dump entirely.
        @exec($cmd);
        return true;
    }
    while (true) {
        $st = @proc_get_status($proc);
        if (!is_array($st) || empty($st['running'])) { break; }
        _ka_tick();
        usleep(250000);
    }
    @proc_close($proc);
    return true;
}

/**
 * Dump one table (or the whole database when $table is '') with mysqldump.
 * Returns the SQL file path, or null when mysqldump is unusable.
 */
function _export_mysqldump($host, $user, $pass, $dbname, $table, $tmp_sql, $exec_available) {
    if (!$exec_available) {
        return null;
    }
    $cmd = 'mysqldump -h ' . escapeshellarg($host)
         . ' -u ' . escapeshellarg($user)
         . ' -p' . escapeshellarg($pass)
         . ' --single-transaction --routines --triggers'
         . ' --add-drop-table --skip-comments'
         . ' --default-character-set=utf8mb4'
         . ' ' . escapeshellarg($dbname);
    if ($table !== '') {
        // --triggers/--routines are database-scoped in mysqldump 5.x and error out on a
        // single-table dump, so a table dump asks for neither.
        $cmd = 'mysqldump -h ' . escapeshellarg($host)
             . ' -u ' . escapeshellarg($user)
             . ' -p' . escapeshellarg($pass)
             . ' --single-transaction --add-drop-table --skip-comments'
             . ' --default-character-set=utf8mb4'
             . ' ' . escapeshellarg($dbname) . ' ' . escapeshellarg($table);
    }
    $cmd .= ' > ' . escapeshellarg($tmp_sql) . ' 2>/dev/null';
    _export_run_keepalive($cmd);
    clearstatcache();
    if (file_exists($tmp_sql) && filesize($tmp_sql) > 50) {
        return $tmp_sql;
    }
    return null;
}

/**
 * Rebuild a dump with the mysql_* extension, streaming rows through mysql_unbuffered_query.
 * Returns the SQL file path, or null after appending to $errors via the caller.
 */
function _export_php_dump($link, $dbname, $table, $tmp_sql) {
    $tables = $table === '' ? _export_table_names($link, $dbname) : array($table);
    if (is_string($tables)) {
        return null;
    }
    if ($table !== '') {
        // A table that does not exist must be an error, not an empty dump the client
        // would happily write into the mirror.
        $exists = @mysql_query('SHOW CREATE TABLE `' . mysql_real_escape_string($table, $link) . '`', $link);
        if (!$exists) {
            return null;
        }
        mysql_free_result($exists);
    }

    $fh = @fopen($tmp_sql, 'wb');
    if (!$fh) {
        return null;
    }
    fwrite($fh, '-- mysql_* export of `' . $dbname . "`\n-- Generated: " . date('Y-m-d H:i:s') . "\n\nSET FOREIGN_KEY_CHECKS=0;\n\n");

    foreach ($tables as $one_table) {
        $create_result = mysql_query('SHOW CREATE TABLE `' . mysql_real_escape_string($one_table, $link) . '`', $link);
        if ($create_result) {
            $create_row = mysql_fetch_row($create_result);
            fwrite($fh, 'DROP TABLE IF EXISTS `' . $one_table . "`;\n" . $create_row[1] . ";\n\n");
            mysql_free_result($create_result);
        }

        // mysql_unbuffered_query streams rows; mysql_query would buffer the whole table.
        $data_result = mysql_unbuffered_query('SELECT * FROM `' . mysql_real_escape_string($one_table, $link) . '`', $link);
        if ($data_result) {
            $num_fields = mysql_num_fields($data_result);
            $cols = array();
            for ($i = 0; $i < $num_fields; $i++) {
                $cols[] = '`' . mysql_field_name($data_result, $i) . '`';
            }
            $col_str = implode(', ', $cols);
            $batch = array();
            $batch_count = 0;
            while ($data_row = mysql_fetch_row($data_result)) {
                _ka_tick();
                $vals = array();
                foreach ($data_row as $val) {
                    $vals[] = ($val === null) ? 'NULL' : "'" . mysql_real_escape_string($val, $link) . "'";
                }
                $batch[] = '(' . implode(', ', $vals) . ')';
                $batch_count++;
                if ($batch_count >= 500) {
                    fwrite($fh, 'INSERT INTO `' . $one_table . '` (' . $col_str . ") VALUES\n" . implode(",\n", $batch) . ";\n");
                    $batch = array();
                    $batch_count = 0;
                }
            }
            if ($batch_count > 0) {
                fwrite($fh, 'INSERT INTO `' . $one_table . '` (' . $col_str . ") VALUES\n" . implode(",\n", $batch) . ";\n");
            }
            fwrite($fh, "\n");
            mysql_free_result($data_result);
        }
    }
    fwrite($fh, "SET FOREIGN_KEY_CHECKS=1;\n");
    fclose($fh);
    clearstatcache();
    if (!file_exists($tmp_sql) || filesize($tmp_sql) <= 50) {
        return null;
    }
    return $tmp_sql;
}

/**
 * gzip the SQL file in 1 MB slices, then base64 the gzip (about 10x smaller than SQL).
 * Returns array('b64' => string) or array('error' => 'message').
 */
function _export_b64_gz($sql_path, $tmp_gz) {
    $gz = @gzopen($tmp_gz, 'wb9');
    if (!$gz) {
        return array('error' => 'Cannot open gzip temp file');
    }
    $in = @fopen($sql_path, 'rb');
    while ($in && !feof($in)) {
        $buf = fread($in, 1048576);
        if ($buf === false) { break; }
        if ($buf === '') { continue; }
        _ka_tick();
        gzwrite($gz, $buf);
    }
    if ($in) { fclose($in); }
    gzclose($gz);

    clearstatcache();
    $gz_size = file_exists($tmp_gz) ? filesize($tmp_gz) : 0;
    if ($gz_size < 50) {
        return array('error' => 'Empty dump');
    }
    if ($gz_size > 83886080) {
        return array('error' => 'Dump too large: ' . $gz_size . ' bytes gz (base64 would not fit the 2G ceiling)');
    }

    $b64 = '';
    $fh2 = @fopen($tmp_gz, 'rb');
    while ($fh2 && !feof($fh2)) {
        $chunk = fread($fh2, 3145728);   // multiple of 3 keeps base64 concatenation valid
        if ($chunk === false) { break; }
        if ($chunk === '') { continue; }
        _ka_tick();
        $b64 .= base64_encode($chunk);
    }
    if ($fh2) { fclose($fh2); }
    return array('b64' => $b64);
}

/**
 * Dump exactly one table to a base64 gzip payload.
 * Returns array('b64' => string) or array('error' => 'message').
 */
function _export_one_table($link, $dbname, $table, $cred, $host_default, $exec_available) {
    $db_user = $cred[0];
    $db_pass = $cred[1];
    $db_host_for_db = (isset($cred[2]) && $cred[2] !== '') ? $cred[2] : $host_default;

    // Refuse an oversized table before it holds a child (see EXPORT_MAX_TABLE_BYTES).
    $too_big = _export_too_large($link, $table);
    if ($too_big !== '') {
        return array('error' => $too_big);
    }

    $tmp_sql = tempnam(sys_get_temp_dir(), 'exp_sql_');
    $tmp_gz  = tempnam(sys_get_temp_dir(), 'exp_gz_');

    $sql_path = _export_mysqldump($db_host_for_db, $db_user, $db_pass, $dbname, $table, $tmp_sql, $exec_available);
    if ($sql_path === null) {
        $sql_path = _export_php_dump($link, $dbname, $table, $tmp_sql);
    }
    if ($sql_path === null) {
        @unlink($tmp_gz); @unlink($tmp_sql);
        return array('error' => 'table not exported: mysqldump and the mysql_* fallback both produced nothing');
    }
    $b64 = _export_b64_gz($sql_path, $tmp_gz);
    @unlink($sql_path);
    @unlink($tmp_gz);
    if (isset($b64['error'])) {
        return array('error' => $b64['error']);
    }
    return $b64;
}

/**
 * Why a table cannot be dumped in one request, or '' when it can (or is unknown).
 *
 * The size comes from the server's own catalogue (SHOW TABLE STATUS), never from
 * dumping the table: knowing the size must not cost the minutes the dump would.
 * Columns are located BY NAME because MySQL decides their order - `Data_length`
 * and `Index_length` are the on-disk footprint, `Rows` is an InnoDB estimate and is
 * only quoted in the message. Any failure to read them returns '' so an unknown
 * size never blocks an export that would have worked.
 */
function _export_too_large($link, $table) {
    $limit = EXPORT_MAX_TABLE_BYTES;
    if ($limit <= 0) {
        return '';
    }
    $res = @mysql_query("SHOW TABLE STATUS LIKE '" . mysql_real_escape_string($table, $link) . "'", $link);
    if (!$res) {
        return '';
    }
    $cols = array();
    $n = @mysql_num_fields($res);
    for ($i = 0; $i < $n; $i++) {
        $cols[strtolower(@mysql_field_name($res, $i))] = $i;
    }
    $row = @mysql_fetch_row($res);
    @mysql_free_result($res);
    if (!is_array($row) || !isset($cols['data_length'])) {
        return '';
    }
    $data = (float) $row[$cols['data_length']];
    $index = isset($cols['index_length']) ? (float) $row[$cols['index_length']] : 0.0;
    $bytes = $data + $index;
    if ($bytes <= $limit) {
        return '';
    }
    $rows = isset($cols['rows']) ? (int) $row[$cols['rows']] : 0;
    return 'table too large for one request: ' . sprintf('%.0f', $bytes / 1048576) . ' MB'
        . ($rows > 0 ? ' (~' . $rows . ' rows)' : '')
        . ' against the ' . sprintf('%.0f', $limit / 1048576) . ' MB per-request limit'
        . ' (EXPORT_MAX_TABLE_BYTES) - dumping it outlives the host FastCGI timeout and'
        . ' stalls every PHP request on the vhost, so it is skipped rather than retried';
}

// -- Timing-safe string comparison (polyfill for hash_equals) --
function _safe_str_equals($a, $b) {
    if (strlen($a) !== strlen($b)) {
        return false;
    }
    $result = 0;
    for ($i = 0; $i < strlen($a); $i++) {
        $result = $result | (ord($a[$i]) ^ ord($b[$i]));
    }
    return ($result === 0);
}
