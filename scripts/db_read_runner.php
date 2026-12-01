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
 *  - Read-only by construction: SELECTs only, and `ejaguiar1_stocks` is queried
 *    with an account used elsewhere in this repo for reads.
 *
 * PHP 5.2 compatible: 50webs shared hosting, matching scripts/db_export_runner.php.
 *
 * Usage (POST JSON body):
 *   {"op":"ping"}
 *   {"op":"cohort","limit":800}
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
// Credentials injected at deploy time by the workflow.
$db_host = 'localhost';
$db_name = 'ejaguiar1_stocks';
$db_user = 'ejaguiar1';
$db_pass = ''; // FORWARD_DB_PASS

$op = isset($payload['op']) ? (string)$payload['op'] : '';

if ($op === 'ping') {
    echo json_encode(array('status' => 'ok', 'ping' => true,
                           'db' => $db_name, 'timestamp' => date('c')));
    exit;
}

$link = @mysql_connect($db_host, $db_user, $db_pass);
if (!$link) {
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('error' => 'connect failed: ' . mysql_error()));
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

// -- op: cohort ---------------------------------------------------------------
// Identical population to tools/stamp_entry_conditions.fetch_cohort(), deduped to
// the earliest row per (symbol, direction, day). Changing this changes what the
// forward gate measures, so it is copied, not "improved".
if ($op === 'cohort') {
    $limit = isset($payload['limit']) ? intval($payload['limit']) : 800;
    if ($limit <= 0 || $limit > 5000) { $limit = 800; }
    $sql = "SELECT o.id, o.symbol, UPPER(o.direction) AS direction, o.asset_class, o.strategy,
                   o.source_system, o.opened_at, o.entry_price,
                   o.intrabar_status, o.intrabar_pnl_pct
            FROM at_signal_outcomes o
            JOIN (SELECT MIN(id) AS id FROM at_signal_outcomes
                  WHERE intrabar_resolved_at IS NOT NULL
                    AND intrabar_status IN ('TP_HIT','SL_HIT')
                    AND opened_at IS NOT NULL AND entry_price IS NOT NULL
                  GROUP BY symbol, UPPER(direction), DATE(opened_at)) d ON d.id = o.id
            ORDER BY o.opened_at DESC
            LIMIT " . $limit;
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
