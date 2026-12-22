<?php
/**
 * db_import_runner.php
 * Server-side DB import helper — deployed temporarily by GitHub Actions.
 * Supports POST body or file mode (FTP-uploaded dumps read from disk).
 *
 * Usage:
 *   POST  /_db_import_tmp.php  (JSON body: token, db, dump)
 *   GET   /_db_import_tmp.php?token=X&db=NAME&file=1  (reads _sync_dumps/NAME.b64gz)
 *   GET   /_db_import_tmp.php?token=X&db=__diag__      (diagnostics)
 */

@set_time_limit(300);
@ini_set('max_execution_time', '300');

// -- Authentication --
$raw   = file_get_contents('php://input');
$_decoded = json_decode($raw, true);
$input = is_array($_decoded) ? $_decoded : array();

$expected_token = 'IMPORT_TOKEN_PLACEHOLDER';
$provided_token = isset($input['token']) ? $input['token'] : (isset($_GET['token']) ? $_GET['token'] : '');

if ($expected_token === '' || substr($expected_token, 0, 7) === 'IMPORT_' || $expected_token !== $provided_token) {
    header('HTTP/1.1 403 Forbidden');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

// -- Config --
// 127.0.0.1 forces TCP; matches MySQL user grant 'admin'@'%' (verified working from
// remote at 2026-05-23). 'localhost' triggers Unix-socket auth which matches the
// 'admin'@'localhost' grant row — that row either doesn't exist or has a different
// password on this server, yielding 1045 for every DB import.
//
// 2026-11-26: Switched to 'localhost' because DB-level grants on torontoevent.net
// (mysql.db table) are keyed to Host='localhost', not Host='127.0.0.1' or '%'.
// The bidirectional sync (db-sync-bidirectional.yml) uses 'localhost' successfully.
// This avoids ERROR 1044 (Access denied for user to database) on 5 of 8 databases.
$db_host = 'localhost';
$db_user = 'IMPORT_DB_USER_PLACEHOLDER';
$db_pass = 'IMPORT_DB_PASS_PLACEHOLDER';

$dbname    = isset($input['db'])   ? $input['db']   : (isset($_GET['db']) ? $_GET['db'] : '');
$dump_b64  = isset($input['dump']) ? $input['dump'] : '';
$file_mode = isset($_GET['file']) && $_GET['file'] === '1';

// -- Write-permission probe --
// Used by the preflight step in db-sync-to-mirror.yml. Without it the workflow
// exported every database for ~55 minutes and only then learned the import user
// could not write them. GET ?db=__diag__&dbs=a,b,c
if ($dbname === '__diag__' && isset($_GET['dbs'])) {
    $probe = array();
    foreach (explode(',', $_GET['dbs']) as $_pdb) {
        $_pdb = trim($_pdb);
        if (!preg_match('/^[a-zA-Z0-9_]+$/', $_pdb)) { continue; }
        $_entry = array('db' => $_pdb, 'writable' => false, 'error' => null);
        try {
            $_ppdo = new PDO("mysql:host=$db_host;dbname=$_pdb;charset=utf8mb4", $db_user, $db_pass, array(
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
            ));
            // Real DDL write on a table name this script owns, dropped immediately.
            // A read-only import user fails with 1144/1044 here, before the export runs.
            $_ppdo->exec('CREATE TABLE IF NOT EXISTS _wprobe_perm (id INT)');
            $_ppdo->exec('DROP TABLE IF EXISTS _wprobe_perm');
            $_entry['writable'] = true;
        } catch (Exception $_e) {
            $_entry['error'] = substr($_e->getMessage(), 0, 200);
        }
        $probe[] = $_entry;
    }
    header('Content-Type: application/json');
    echo json_encode(array('status' => 'ok', 'diag' => true, 'probe' => $probe));
    exit;
}

// -- Diagnostics mode --
if ($dbname === '__diag__') {
    $_dis_raw = explode(',', ini_get('disable_functions'));
    $_dis_fns = array();
    foreach ($_dis_raw as $_df) { $_dis_fns[] = trim($_df); }

    $dump_dir = dirname(__FILE__) . '/_sync_dumps';
    $dump_files = array();
    if (is_dir($dump_dir)) {
        $dh = opendir($dump_dir);
        if ($dh) {
            while (($f = readdir($dh)) !== false) {
                if (substr($f, -6) === '.b64gz') {
                    $dump_files[] = $f . ' (' . round(filesize($dump_dir . '/' . $f) / 1024, 1) . ' KB)';
                }
            }
            closedir($dh);
        }
    }

    header('Content-Type: application/json');
    echo json_encode(array(
        'status' => 'ok',
        'diag' => true,
        'php_version' => PHP_VERSION,
        'exec_available' => function_exists('exec') && !in_array('exec', $_dis_fns),
        'pdo_available' => class_exists('PDO'),
        'gzdecode_available' => function_exists('gzdecode'),
        'db_user' => $db_user,
        'db_host' => $db_host,
        'dump_dir_exists' => is_dir($dump_dir),
        'dump_files' => $dump_files,
        'disabled_functions' => implode(', ', array_slice($_dis_fns, 0, 20)),
    ));
    exit;
}

// -- File mode: read dump from FTP-uploaded file --
if ($file_mode && $dbname !== '') {
    $dump_file = dirname(__FILE__) . '/_sync_dumps/' . basename($dbname) . '.b64gz';
    if (file_exists($dump_file)) {
        // Marker only: the decode step below streams this file in 3 MB slices. Reading it into
        // $dump_b64 here would reintroduce the 25 MB string this change exists to avoid.
        $dump_b64 = 'FILE';
    } else {
        header('HTTP/1.1 404 Not Found');
        header('Content-Type: application/json');
        echo json_encode(array('error' => 'Dump file not found: ' . basename($dbname) . '.b64gz'));
        exit;
    }
}

if ($dbname === '' || $dump_b64 === '') {
    header('HTTP/1.1 400 Bad Request');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Missing db or dump. file_mode=' . ($file_mode ? '1' : '0') . ' b64_len=' . strlen($dump_b64)));
    exit;
}

if (!preg_match('/^[a-zA-Z0-9_]+$/', $dbname)) {
    header('HTTP/1.1 400 Bad Request');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Invalid database name'));
    exit;
}

// -- Decode dump (streamed) --
// The old path ran base64_decode -> gzdecode -> explode("\n") over the whole dump: three full
// copies at once. favcreators.b64gz is 25 MB, so the SQL is ~100 MB and the request died as a
// bare HTTP 500 before PHP could report anything. Stream base64 -> .gz -> filtered .sql instead,
// so peak memory is one 3 MB slice no matter how large the database is.
$tmp_gz  = tempnam(sys_get_temp_dir(), 'imp_gz_');
$tmp_sql = tempnam(sys_get_temp_dir(), 'imp_sql_');

$decode_error = '';
if ($file_mode && isset($dump_file) && $dump_file !== '') {
    $src = @fopen($dump_file, 'rb');
    $dst = @fopen($tmp_gz, 'wb');
    if (!$src || !$dst) {
        $decode_error = 'Cannot open dump file for streaming: ' . basename($dump_file);
    } else {
        while (!feof($src)) {
            $chunk = fread($src, 3145728);      // multiple of 4 keeps base64 chunks aligned
            if ($chunk === false) { break; }
            if ($chunk === '') { continue; }
            $dec = base64_decode($chunk, true);
            if ($dec === false) {
                $decode_error = 'Invalid base64 in ' . basename($dump_file) . ' (chunk ' . strlen($chunk) . ' bytes)';
                break;
            }
            fwrite($dst, $dec);
        }
        fclose($src);
        fclose($dst);
    }
} else {
    $raw = base64_decode($dump_b64, true);
    if ($raw === false) {
        $decode_error = 'Invalid base64 data (b64_len=' . strlen($dump_b64) . ')';
    } else {
        file_put_contents($tmp_gz, $raw);
        unset($raw);
    }
    unset($dump_b64);
}

if ($decode_error !== '') {
    @unlink($tmp_gz); @unlink($tmp_sql);
    header('HTTP/1.1 400 Bad Request');
    header('Content-Type: application/json');
    echo json_encode(array('error' => $decode_error));
    exit;
}

$gz = @gzopen($tmp_gz, 'rb');
$out = @fopen($tmp_sql, 'wb');
if (!$gz || !$out) {
    @unlink($tmp_gz); @unlink($tmp_sql);
    header('HTTP/1.1 500 Internal Server Error');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Cannot open decompression streams'));
    exit;
}

fwrite($out, "SET FOREIGN_KEY_CHECKS=0;\nSET SQL_MODE='NO_AUTO_VALUE_ON_ZERO';\n");
while (!gzeof($gz)) {
    $line = gzgets($gz, 1048576);
    if ($line === false) { break; }
    // MySQL 8.0 -> MariaDB collation fix, plus dropping dump-tool chatter, per line.
    $line = str_replace('utf8mb4_0900_ai_ci', 'utf8mb4_general_ci', $line);
    $line = str_replace('utf8mb4_0900_as_cs', 'utf8mb4_general_ci', $line);
    $trimmed = ltrim($line);
    if (strpos($trimmed, 'mysqldump:') === 0 || strpos($trimmed, 'mariadb-dump:') === 0) {
        continue;
    }
    fwrite($out, $line);
}
fwrite($out, "\nSET FOREIGN_KEY_CHECKS=1;\n");
gzclose($gz);
fclose($out);
@unlink($tmp_gz);

$sql_len = filesize($tmp_sql);
$import_errors = array();
$import_errors = array();

// -- Import via mysql CLI (fastest) --
$import_ok = false;
$method_used = 'none';

$_dis_raw = explode(',', ini_get('disable_functions'));
$_dis_fns = array();
foreach ($_dis_raw as $_df) { $_dis_fns[] = trim($_df); }
$exec_ok = function_exists('exec') && !in_array('exec', $_dis_fns);

if ($exec_ok) {
    $method_used = 'exec';
    $tmp_file = $tmp_sql;   // already streamed to disk above; no in-memory SQL exists

    $escaped_pass = escapeshellarg($db_pass);
    $escaped_user = escapeshellarg($db_user);
    $escaped_db   = escapeshellarg($dbname);
    $cmd = "mysql -h " . escapeshellarg($db_host) . " -u $escaped_user -p$escaped_pass $escaped_db --force < " . escapeshellarg($tmp_file) . " 2>&1";

    $out = array();
    $exit_code = -1;
    exec($cmd, $out, $exit_code);

    if ($exit_code === 0) {
        $import_ok = true;
        @unlink($tmp_sql);      // only on success - the PDO fallback below still needs the file
    } else {
        $import_errors[] = 'exec exit=' . $exit_code . ': ' . implode(' ', array_slice($out, 0, 5));
    }
}

// -- Fallback: PDO --
if (!$import_ok) {
    $method_used = $exec_ok ? 'exec_failed_then_pdo' : 'pdo';
    try {
        $pdo = new PDO("mysql:host=$db_host;dbname=$dbname;charset=utf8mb4", $db_user, $db_pass, array(
            PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
        ));
        $pdo->setAttribute(PDO::MYSQL_ATTR_USE_BUFFERED_QUERY, true);
        $pdo->exec('SET FOREIGN_KEY_CHECKS=0');
        $pdo->exec('SET SQL_MODE="NO_AUTO_VALUE_ON_ZERO"');
        $pdo->exec("SET NAMES 'utf8mb4'");

        if ($sql_len > 67108864) {
            throw new Exception('PDO fallback declined: SQL is ' . $sql_len . ' bytes; only the mysql CLI can stream it');
        }
        $sql = file_get_contents($tmp_sql);
        $statements = preg_split('/;\s*\n/', $sql, -1, PREG_SPLIT_NO_EMPTY);
        $executed = 0;
        $skipped = 0;
        $critical_errs = array();
        $noncritical_errs = 0;
        foreach ($statements as $stmt) {
            $stmt = trim($stmt);
            if ($stmt === '' || substr($stmt, 0, 2) === '--') continue;
            // Skip non-SQL noise
            if (strpos($stmt, 'mysqldump:') !== false && strpos($stmt, 'SELECT') === false) { $skipped++; continue; }
            try {
                $pdo->exec($stmt);
                $executed++;
            } catch (PDOException $e) {
                $msg = $e->getMessage();
                $code = $e->getCode();
                // Non-critical: table exists (1050), duplicate key (1062) — expected on re-sync
                if ($code == '42S01' || $code == '23000' || strpos($msg, '1050') !== false || strpos($msg, '1062') !== false) {
                    $noncritical_errs++;
                } else {
                    if (count($critical_errs) < 5) {
                        $critical_errs[] = substr($msg, 0, 200);
                    }
                }
            }
        }
        $pdo->exec('SET FOREIGN_KEY_CHECKS=1');

        // Success if we executed statements and have no critical errors
        $import_ok = ($executed > 0 && count($critical_errs) === 0);
        if (!empty($critical_errs)) {
            $import_errors[] = 'PDO: ' . $executed . ' ok, ' . count($critical_errs) . ' critical, ' . $noncritical_errs . ' non-critical: ' . implode(' | ', $critical_errs);
        } elseif ($noncritical_errs > 0) {
            $import_errors[] = 'PDO: ' . $executed . ' ok, ' . $noncritical_errs . ' non-critical (table-exists/dup-key, expected)';
        }
    } catch (Exception $e) {
        $import_errors[] = 'PDO connect failed: ' . $e->getMessage();
    }
}

header('Content-Type: application/json');
echo json_encode(array(
    'status'    => $import_ok ? 'ok' : 'error',
    'db'        => $dbname,
    'method'    => $method_used,
    'sql_bytes' => $sql_len,
    'errors'    => $import_errors,
    'timestamp' => date('c'),
));
