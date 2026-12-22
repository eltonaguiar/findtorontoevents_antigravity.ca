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
 * Usage: GET /_db_export_tmp.php?token=SECRET&db=ALL
 *        GET /_db_export_tmp.php?token=SECRET&db=ejaguiar1_events
 *        GET /_db_export_tmp.php?token=SECRET&db=__ping__
 */

// -- Surface PHP errors in the response --
// The host replaces any fatal with a generic "Server error!" page, which makes a broken deploy
// undiagnosable from the workflow log. With display_errors on, the response body carries the
// real message (file, line, reason) even for a compile-time failure.
@ini_set('display_errors', '1');
@ini_set('html_errors', '0');
error_reporting(E_ALL);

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
@set_time_limit(300);
@ini_set('max_execution_time', '300');
// The export holds several copies of the dump at peak (raw string, gzencode, base64, json_encode).
// A 128M ceiling dies on any real database, so raise it and free each copy as soon as it is consumed.
@ini_set('memory_limit', '512M');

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

$requested_db    = isset($_GET['db']) ? $_GET['db'] : 'ALL';
$requested_table = isset($_GET['table']) ? $_GET['table'] : '';
$list_tables     = isset($_GET['list_tables']) && $_GET['list_tables'] === '1';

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

foreach ($databases_to_export as $dbname) {
    @set_time_limit(120);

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
    $have_dump = false;

    // ?list_tables=1 - let the caller export ONE TABLE per request. A single table is far
    // smaller than a whole database, which is what pushed stocks past the 512M memory_limit.
    if ($list_tables) {
        $lk = @mysql_connect($db_host_for_db, $db_user, $db_pass);
        if (!$lk) {
            $errors[] = 'Connect failed for ' . $dbname . ' at ' . $db_host_for_db . ': ' . mysql_error();
            continue;
        }
        if (!@mysql_select_db($dbname, $lk)) {
            $errors[] = 'Select DB failed for ' . $dbname . ': ' . mysql_error($lk);
            mysql_close($lk);
            continue;
        }
        $tbls = array();
        $tr = mysql_query('SHOW TABLES', $lk);
        if ($tr) {
            while ($trow2 = mysql_fetch_row($tr)) {
                $tbls[] = $trow2[0];
            }
            mysql_free_result($tr);
        }
        mysql_close($lk);
        $results[$dbname] = $tbls;
        continue;
    }

    if ($_exec_available) {
        $cmd = 'mysqldump -h ' . escapeshellarg($db_host_for_db)
             . ' -u ' . escapeshellarg($db_user)
             . ' -p' . escapeshellarg($db_pass)
             . ' --single-transaction --routines --triggers'
             . ' --add-drop-table --skip-comments'
             . ' --default-character-set=utf8mb4'
             . ' ' . escapeshellarg($dbname)
             . ($requested_table !== '' ? ' ' . escapeshellarg($requested_table) : '')
             . ' > ' . escapeshellarg($tmp_sql) . ' 2>/dev/null';
        @exec($cmd);
        clearstatcache();
        if (file_exists($tmp_sql) && filesize($tmp_sql) > 50) {
            $have_dump = true;
        }
    }

    if (!$have_dump) {
        $link = @mysql_connect($db_host_for_db, $db_user, $db_pass);
        if (!$link) {
            $errors[] = 'Connect failed for ' . $dbname . ' at ' . $db_host_for_db . ': ' . mysql_error();
            @unlink($tmp_gz); @unlink($tmp_sql);
            continue;
        }
        if (!@mysql_select_db($dbname, $link)) {
            $errors[] = 'Select DB failed for ' . $dbname . ': ' . mysql_error($link);
            mysql_close($link);
            @unlink($tmp_gz); @unlink($tmp_sql);
            continue;
        }

        $fh = @fopen($tmp_sql, 'wb');
        if (!$fh) {
            $errors[] = 'Cannot open temp file for ' . $dbname;
            mysql_close($link);
            @unlink($tmp_gz); @unlink($tmp_sql);
            continue;
        }
        fwrite($fh, '-- mysql_* export of `' . $dbname . "`\n-- Generated: " . date('Y-m-d H:i:s') . "\n\nSET FOREIGN_KEY_CHECKS=0;\n\n");

        $tables_result = mysql_query('SHOW TABLES', $link);
        if ($tables_result) {
            while ($trow = mysql_fetch_row($tables_result)) {
                $table = $trow[0];
                if ($requested_table !== '' && $table !== $requested_table) {
                    continue;   // one table per request keeps every response small
                }

                $create_result = mysql_query('SHOW CREATE TABLE `' . mysql_real_escape_string($table, $link) . '`', $link);
                if ($create_result) {
                    $create_row = mysql_fetch_row($create_result);
                    fwrite($fh, 'DROP TABLE IF EXISTS `' . $table . "`;\n" . $create_row[1] . ";\n\n");
                    mysql_free_result($create_result);
                }

                // mysql_unbuffered_query streams rows; mysql_query would buffer the whole table.
                $data_result = mysql_unbuffered_query('SELECT * FROM `' . mysql_real_escape_string($table, $link) . '`', $link);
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
                        $vals = array();
                        foreach ($data_row as $val) {
                            $vals[] = ($val === null) ? 'NULL' : "'" . mysql_real_escape_string($val, $link) . "'";
                        }
                        $batch[] = '(' . implode(', ', $vals) . ')';
                        $batch_count++;
                        if ($batch_count >= 500) {
                            fwrite($fh, 'INSERT INTO `' . $table . '` (' . $col_str . ") VALUES\n" . implode(",\n", $batch) . ";\n");
                            $batch = array();
                            $batch_count = 0;
                        }
                    }
                    if ($batch_count > 0) {
                        fwrite($fh, 'INSERT INTO `' . $table . '` (' . $col_str . ") VALUES\n" . implode(",\n", $batch) . ";\n");
                    }
                    fwrite($fh, "\n");
                    mysql_free_result($data_result);
                }
            }
            mysql_free_result($tables_result);
        }
        fwrite($fh, "SET FOREIGN_KEY_CHECKS=1;\n");
        fclose($fh);
        mysql_close($link);
        $have_dump = true;
    }

    // Compress the SQL file in 1 MB slices, then base64 the gzip (about 10x smaller than SQL).
    $gz = @gzopen($tmp_gz, 'wb9');
    if (!$gz) {
        $errors[] = 'Cannot open gzip temp for ' . $dbname;
        @unlink($tmp_sql); @unlink($tmp_gz);
        continue;
    }
    $in = @fopen($tmp_sql, 'rb');
    while ($in && !feof($in)) {
        $buf = fread($in, 1048576);
        if ($buf === false) { break; }
        if ($buf === '') { continue; }
        gzwrite($gz, $buf);
    }
    if ($in) { fclose($in); }
    gzclose($gz);
    @unlink($tmp_sql);

    clearstatcache();
    $gz_size = file_exists($tmp_gz) ? filesize($tmp_gz) : 0;
    if ($gz_size < 50) {
        $errors[] = 'Empty dump for ' . $dbname;
        @unlink($tmp_gz);
        continue;
    }
    if ($gz_size > 83886080) {
        $errors[] = 'Dump too large for ' . $dbname . ': ' . $gz_size . ' bytes gz (base64 would not fit the 512M ceiling)';
        @unlink($tmp_gz);
        continue;
    }

    $b64 = '';
    $fh2 = @fopen($tmp_gz, 'rb');
    while ($fh2 && !feof($fh2)) {
        $chunk = fread($fh2, 3145728);   // multiple of 3 keeps base64 concatenation valid
        if ($chunk === false) { break; }
        if ($chunk === '') { continue; }
        $b64 .= base64_encode($chunk);
    }
    if ($fh2) { fclose($fh2); }
    @unlink($tmp_gz);
    $results[$dbname . ($requested_table !== '' ? '.' . $requested_table : '')] = $b64;
}

header('Content-Type: application/json');
$response = array(
    'status'    => (count($errors) === 0) ? 'ok' : 'partial',
    'exported'  => array_keys($results),
    'errors'    => $errors,
    'dumps'     => $results,
    'timestamp' => date('c')
);
echo json_encode($response);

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
