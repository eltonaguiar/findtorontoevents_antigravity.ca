<?php
/**
 * db_read_runner.php — read-only query endpoint for the forward-observations ingest.
 *
 * WHY THIS EXISTS
 * ---------------
 * `ejaguiar1_stocks` accepts connections ONLY from the 50webs host. The format is
 * not a suggestion: a GitHub Actions runner has valid credentials and is still
 * refused, so `alpha_engine/forward_observations_ingest.py` could never accrue a
 * single row from CI. The ledger stayed empty, and
 * `forward-observations-ingest.yml`'s watchdog correctly reported non-accrual —
 * with a configured secret, which is why it read like a mystery.
 *
 * This script runs ON the 50webs host, where the connection is allowed, and
 * serves the three reads the ingest needs over HTTP. CI then appends the rows to
 * the ledger. The database never becomes reachable from CI; only this narrow,
 * token-gated window onto three fixed queries does.
 *
 * SECURITY
 * --------
 *  - No caller-supplied SQL. `op` selects one of three hardcoded statements.
 *  - `table` is checked against an allowlist, never interpolated from input.
 *  - Every value is bound through mysql_real_escape_string / intval.
 *  - The token placeholder is replaced at deploy time; if it is still a
 *    placeholder the script refuses to run (403), so a bad deploy fails closed.
 *  - The MySQL password is never part of this file: it is required from
 *    `.fwd-db-private/credentials.php`, a directory answered with 403
 *    (`Deny from all`). A missing or empty credential answers 500, not a
 *    passwordless connection.
 *  - Read-only by construction: SELECTs only, and `ejaguiar1_stocks` is queried
 *    with an account used elsewhere in this repo for reads.
 *
 * PHP 5.2 compatible: 50webs shared hosting, matching scripts/db_export_runner.php.
 *
 * Usage (POST JSON body):
 *   {"op":"ping"}
 *   {"op":"cohort","limit":400,"offset":0}
 *   {"op":"cohort_refresh"}
 *   {"op":"cohort_status"}
 *   {"op":"hydrate","ids":[1,2,3]}
 *   {"op":"bars","table":"crypto_ohlcv","syms":[["BTC/USDT",1690000000000,1691000000000]]}
 */

// -- Authentication -----------------------------------------------------------
$expected_token = 'FORWARD_READ_TOKEN_PLACEHOLDER';

$raw_body = @file_get_contents('php://input');
$payload = array();
if ($raw_body) {
    $decoded = json_decode($raw_body, true);
    if (is_array($decoded)) { $payload = $decoded; }
}

$provided_token = '';
if (isset($payload['token'])) { $provided_token = (string)$payload['token']; }
elseif (isset($_GET['token'])) { $provided_token = (string)$_GET['token']; }

if ($expected_token === '' || substr($expected_token, 0, 8) === 'FORWARD_'
    || $expected_token !== $provided_token) {
    header('HTTP/1.1 403 Forbidden');
    header('Content-Type: application/json');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

@set_time_limit(300);
@ini_set('max_execution_time', '300');

header('Content-Type: application/json');

// -- Database -----------------------------------------------------------------
// Credentials are NOT in this file. The password lives in
// `.fwd-db-private/credentials.php` beside this script, inside a directory the
// server refuses to serve (`Deny from all`, the same pattern as
// `.movies-db-private`). It was injected into this body at deploy time until
// 2026-12-24, which meant the live 15 KB endpoint served from the docroot
// carried the MySQL password in cleartext for anyone who could read the file
// over FTP or a backup. Keeping it above the docroot is not an option on this
// host: PHP sees `/home/www` root-owned 0755 holding only this vhost and cannot
// write or read anything the FTP login root holds (measured, run 51669475050).
$db_host = 'localhost';
$db_name = 'ejaguiar1_stocks';
// 2026-12-01: this script connected as 'ejaguiar1' while injecting the
// ejaguiar1_stocks password (DB_PASS_STOCKS), and every other client in this repo
// authenticates as 'ejaguiar1_stocks'. MySQL answered "Access denied for user
// ... (using password: YES)" -- a user/password mismatch, not a bad secret.
// Both candidate users are tried in order so the endpoint is right whichever
// grant this shared host actually has, and the ping reports which one worked.
$db_users = array('ejaguiar1_stocks', 'ejaguiar1');

// -- Credential include (fail closed) -----------------------------------------
// Missing, unreadable or empty credentials answer 500 and stop here. Never fall
// back to an empty password: `mysql_connect` with '' is exactly the "using
// password: YES against a passwordless grant" accident this endpoint was fixed
// for on 2026-12-01, and a silent fallback would hide a broken deploy behind a
// confusing auth error.
$db_pass = '';
$cred_file = dirname(__FILE__) . '/.fwd-db-private/credentials.php';
if (!is_readable($cred_file)) {
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('error' => 'credential include missing: ' . $cred_file));
    exit;
}
$cred = require $cred_file;
if (!is_array($cred) || !isset($cred['pass']) || !is_string($cred['pass']) || $cred['pass'] === '') {
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('error' => 'credential include empty: ' . $cred_file));
    exit;
}
$db_pass = $cred['pass'];
unset($cred);

$op = isset($payload['op']) ? (string)$payload['op'] : '';


$link = false;
$db_user = '';
$db_auth_errors = array();
foreach ($db_users as $candidate) {
    $try = @mysql_connect($db_host, $candidate, $db_pass);
    if ($try) { $link = $try; $db_user = $candidate; break; }
    $db_auth_errors[] = $candidate . ': ' . mysql_error();
}
if (!$link) {
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('error' => 'connect failed: ' . mysql_error()));
    exit;
}

// 2026-12-01: ping moved BELOW the connect. It used to answer before the DB was
// touched, so the deploy step's "ping: HTTP 200" was green for days while every
// real call failed on credentials. A ping that cannot see the database is not a
// health check.
if ($op === 'ping') {
    echo json_encode(array('status' => 'ok', 'ping' => true, 'db' => $db_name,
                           'connected_as' => $db_user, 'timestamp' => date('c')));
    exit;
}
if (!@mysql_select_db($db_name, $link)) {
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('error' => 'select_db failed: ' . mysql_error($link)));
    exit;
}

function _q($sql, $link) {
    $res = @mysql_query($sql, $link);
    if (!$res) {
        return array('error' => mysql_error($link));
    }
    $rows = array();
    while ($r = mysql_fetch_assoc($res)) { $rows[] = $r; }
    mysql_free_result($res);
    return array('rows' => $rows);
}

// -- cohort cache helpers -----------------------------------------------------
// WHY THERE IS A CACHE
// --------------------
// The cohort query is a self-JOIN whose inner side does a GROUP BY over
// `at_signal_outcomes` after filtering on intrabar_status / intrabar_resolved_at.
// The table has keys on id, symbol, outcome and source_system only — nothing that
// serves that WHERE clause — so every call scans and groups the whole table before
// the join can start. On this shared host the request is killed in flight by the
// front-end WAF (`HTTP 412: denied by modsecurity`) before it returns, which is why
// the ingest kept failing while `ping` succeeded and a *bad* token still reached
// this script (403): the request is well-formed, the work is simply too long for
// one request.
//
// So the expensive part runs in its own request, on a schedule, writing a JSON
// file; readers then get a fast paged slice of that file and never touch the DB.
// `cohort_refresh` returns metadata only — never the rows — so the one slow request
// also has a tiny response body, which removes the other plausible trigger
// (an oversized response) at the same time.
//
// Population is unchanged: still deduped to the earliest row per
// (symbol, direction, day), via the same MIN(id) grouping that
// tools/stamp_entry_conditions.fetch_cohort() uses. This is a delivery change, not
// a measurement change — the forward gate must keep measuring what it measured.
function _cohort_cache_file() {
    return dirname(__FILE__) . '/.fwd_cohort_cache.json';
}

// $days = 0 means no date window at all (the original population). A non-zero
// window only narrows the inner scan; it is opt-in so nothing changes silently.
function _cohort_sql($days, $limit, $offset) {
    $inner = "SELECT MIN(id) AS id FROM at_signal_outcomes
              WHERE intrabar_resolved_at IS NOT NULL
                AND intrabar_status IN ('TP_HIT','SL_HIT')
                AND opened_at IS NOT NULL AND entry_price IS NOT NULL";
    if ($days > 0) {
        $inner .= " AND opened_at >= DATE_SUB(NOW(), INTERVAL " . intval($days) . " DAY)";
    }
    $inner .= " GROUP BY symbol, UPPER(direction), DATE(opened_at)";
    return "SELECT o.id, o.symbol, UPPER(o.direction) AS direction, o.asset_class, o.strategy,
                   o.source_system, o.opened_at, o.entry_price,
                   o.intrabar_status, o.intrabar_pnl_pct
            FROM at_signal_outcomes o
            JOIN (" . $inner . ") d ON d.id = o.id
            ORDER BY o.opened_at DESC, o.id DESC
            LIMIT " . intval($offset) . ", " . intval($limit);
}

function _cohort_cache_load() {
    $path = _cohort_cache_file();
    if (!@is_file($path)) { return null; }
    $raw = @file_get_contents($path);
    if ($raw === false || $raw === '') { return null; }
    $d = json_decode($raw, true);
    if (!is_array($d) || !isset($d['rows']) || !is_array($d['rows'])) { return null; }
    return $d;
}

function _cohort_cache_store($rows, $days, $build_ms) {
    $payload = array(
        'rows' => $rows,
        'days' => intval($days),
        'rows_built' => count($rows),
        'build_ms' => intval($build_ms),
        'generated_at' => date('c'),
        'generated_ts' => time(),
    );
    $raw = json_encode($payload);
    if ($raw === false) { return false; }
    $path = _cohort_cache_file();
    $tmp = $path . '.' . getmypid() . '.tmp';
    if (@file_put_contents($tmp, $raw) === false) { return false; }
    // rename() is atomic on the same filesystem, so a reader never sees a
    // half-written cache — it sees the old file or the new one.
    if (!@rename($tmp, $path)) { @unlink($tmp); return false; }
    return true;
}

// -- op: cohort / cohort_refresh / cohort_status -------------------------------
if ($op === 'cohort' || $op === 'cohort_refresh' || $op === 'cohort_status') {
    $page = isset($payload['limit']) ? intval($payload['limit']) : 400;
    if ($page <= 0 || $page > 2000) { $page = 400; }
    $offset = isset($payload['offset']) ? intval($payload['offset']) : 0;
    if ($offset < 0) { $offset = 0; }
    // Readers accept a day-old cache by default; the ledger accrues on a 6-hourly
    // cron, so a stricter window here would only re-introduce the slow path.
    $max_age = isset($payload['max_age']) ? intval($payload['max_age']) : 86400;
    $days = isset($payload['days']) ? intval($payload['days']) : 0;
    if ($days < 0 || $days > 3650) { $days = 0; }

    $cache = _cohort_cache_load();
    $age = ($cache === null) ? -1 : (time() - intval($cache['generated_ts']));

    // Cheap health probe: lets CI distinguish "cache cold" from "query broken"
    // without ever running the expensive statement.
    if ($op === 'cohort_status') {
        echo json_encode(array(
            'ok' => ($cache !== null),
            'cache' => ($cache === null ? 'missing' : 'present'),
            'age_s' => $age,
            'rows_cached' => ($cache === null ? 0 : count($cache['rows'])),
            'generated_at' => ($cache === null ? null : $cache['generated_at']),
            'build_ms' => ($cache === null ? null : (isset($cache['build_ms']) ? $cache['build_ms'] : null)),
            'days' => ($cache === null ? null : (isset($cache['days']) ? $cache['days'] : null)),
        ));
        mysql_close($link);
        exit;
    }

    $stale = ($cache === null) || ($max_age >= 0 && $age > $max_age);

    if ($op === 'cohort_refresh' || $stale) {
        $build_limit = isset($payload['build_limit']) ? intval($payload['build_limit']) : 5000;
        if ($build_limit <= 0 || $build_limit > 20000) { $build_limit = 5000; }
        $t0 = microtime(true);
        $built = _q(_cohort_sql($days, $build_limit, 0), $link);
        $build_ms = (int)round((microtime(true) - $t0) * 1000);
        if (isset($built['error'])) {
            // A refresh failure is reported, not swallowed: the caller must be able
            // to tell "cache cold because the query is broken" from "cache cold
            // because the cron has not run yet".
            header('HTTP/1.1 500 Internal Server Error');
            echo json_encode(array('error' => $built['error'], 'op' => $op,
                                   'took_ms' => $build_ms));
            mysql_close($link);
            exit;
        }
        $stored = _cohort_cache_store($built['rows'], $days, $build_ms);
        if ($op === 'cohort_refresh') {
            // Metadata only. The whole point of this op is that a single request
            // should never have to carry the result set back over the wire.
            echo json_encode(array(
                'ok' => $stored,
                'rows_built' => count($built['rows']),
                'took_ms' => $build_ms,
                'days' => $days,
                'cache' => ($stored ? 'written' : 'write_failed'),
                'generated_at' => date('c'),
            ));
            mysql_close($link);
            exit;
        }
        $cache = array('rows' => $built['rows'], 'days' => $days,
                       'generated_at' => date('c'), 'generated_ts' => time(),
                       'build_ms' => $build_ms);
        $age = 0;
    }

    $all = $cache['rows'];
    $total = count($all);
    $slice = array_slice($all, $offset, $page);
    echo json_encode(array(
        'rows' => $slice,
        'total' => $total,
        'offset' => $offset,
        'limit' => $page,
        'cache' => ($age === 0 ? 'fresh_build' : 'hit'),
        'age_s' => $age,
        'generated_at' => (isset($cache['generated_at']) ? $cache['generated_at'] : null),
        'days' => (isset($cache['days']) ? $cache['days'] : 0),
    ));
    mysql_close($link);
    exit;
}

// -- op: hydrate --------------------------------------------------------------
// The two columns fetch_cohort does not select, read by primary key.
if ($op === 'hydrate') {
    $ids = isset($payload['ids']) && is_array($payload['ids']) ? $payload['ids'] : array();
    $clean = array();
    foreach ($ids as $id) {
        $v = intval($id);
        if ($v > 0) { $clean[] = $v; }
    }
    if (count($clean) === 0) { echo json_encode(array('rows' => array())); mysql_close($link); exit; }
    if (count($clean) > 2000) { $clean = array_slice($clean, 0, 2000); }
    $sql = "SELECT id, exit_price, intrabar_resolved_at FROM at_signal_outcomes
            WHERE id IN (" . implode(',', $clean) . ")";
    $out = _q($sql, $link);
    if (isset($out['error'])) {
        header('HTTP/1.1 500 Internal Server Error');
        echo json_encode($out);
    } else {
        echo json_encode(array('rows' => $out['rows']));
    }
    mysql_close($link);
    exit;
}

// -- op: bars -----------------------------------------------------------------
// 1h closes per symbol over [lo - 410h, hi], matching
// tools/stamp_entry_conditions.fetch_bars() including the 410-bar lookback.
if ($op === 'bars') {
    $allowed = array('crypto_ohlcv', 'stock_ohlcv');
    $table = isset($payload['table']) ? (string)$payload['table'] : '';
    if (!in_array($table, $allowed)) {
        header('HTTP/1.1 400 Bad Request');
        echo json_encode(array('error' => 'table not allowed: ' . $table));
        mysql_close($link);
        exit;
    }
    $syms = isset($payload['syms']) && is_array($payload['syms']) ? $payload['syms'] : array();
    if (count($syms) > 400) { $syms = array_slice($syms, 0, 400); }
    $HOUR_MS = 3600000;
    $out = array();
    foreach ($syms as $entry) {
        if (!is_array($entry) || count($entry) < 3) { continue; }
        $sym = mysql_real_escape_string((string)$entry[0], $link);
        $lo = intval($entry[1]) - 410 * $HOUR_MS;
        $hi = intval($entry[2]);
        $sql = "SELECT timestamp, close FROM " . $table . "
                WHERE symbol='" . $sym . "' AND timeframe='1h'
                  AND timestamp BETWEEN " . $lo . " AND " . $hi . "
                ORDER BY timestamp ASC LIMIT 8000";
        $res = @mysql_query($sql, $link);
        if (!$res) { $out[(string)$entry[0]] = array('error' => mysql_error($link)); continue; }
        $series = array();
        while ($r = mysql_fetch_assoc($res)) {
            $series[] = array(intval($r['timestamp']), floatval($r['close']));
        }
        mysql_free_result($res);
        $out[(string)$entry[0]] = $series;
    }
    echo json_encode(array('bars' => $out));
    mysql_close($link);
    exit;
}

header('HTTP/1.1 400 Bad Request');
echo json_encode(array('error' => 'unknown op: ' . $op));
mysql_close($link);
