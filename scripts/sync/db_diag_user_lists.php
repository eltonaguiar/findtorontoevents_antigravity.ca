<?php
/**
 * db_diag_user_lists.php -- Token-gated read-only diagnostic for user_lists.
 * PHP 5.2-safe. No closures, no short array syntax, no ?:, no ??.
 *
 * Exists because the only authenticated reader of a synced user list is a
 * browser session on that domain: .ca cookies do not carry to torontoevent.net,
 * so "did the sync land" cannot be answered by calling the API. This answers
 * "how many creators does user N have here, and is the write queued".
 *
 * Usage:
 *   GET /db_diag_user_lists.php?token=SECRET&db=ejaguiar1_favcreators
 *   GET /db_diag_user_lists.php?token=SECRET&db=ejaguiar1_favcreators&user_id=2
 *
 * With user_id: one row. Without: the 25 largest lists (so a full scan of a
 * large user_lists table does not land in an HTTP response).
 * Read-only: SELECT and SHOW only.
 */

header('Content-Type: application/json');

$expected_token   = isset($_GET['token']) ? $_GET['token'] : '';
$configured_token = 'SYNC_TOKEN_PLACEHOLDER';

if ($configured_token === '' || $expected_token === '' || $expected_token !== $configured_token) {
    header('HTTP/1.1 403 Forbidden');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

$db_host   = 'localhost';
$db_user   = 'DB_USER_PLACEHOLDER';
$db_pass   = 'DB_PASS_PLACEHOLDER';
$requested = isset($_GET['db']) ? $_GET['db'] : '';
$user_id   = isset($_GET['user_id']) ? (int) $_GET['user_id'] : -1;

require_once dirname(__FILE__) . '/sync_config.php';

$user_tables_map = sync_get_user_tables();
$all_dbs = array_keys($user_tables_map);

if ($requested === 'ALL') {
    $dbs = $all_dbs;
} elseif ($requested !== '' && in_array($requested, $all_dbs)) {
    $dbs = array($requested);
} else {
    echo json_encode(array('error' => 'Invalid db parameter. Use one of: ' . implode(', ', $all_dbs) . ', or ALL'));
    exit;
}

// ── One user_list row, as the synced data actually sits on this host ─────────
function _diag_list_row($conn, $uid) {
    $out = array(
        'user_id'         => (int) $uid,
        'email'           => null,
        'creators'        => null,
        'creators_bytes'  => null,
        'row_sync_version' => null,
        'pending_changelog' => 0,
        'pending_operations' => array(),
        'pending_versions'   => array(),
        'last_queued_at'     => null,
    );

    $eq = @$conn->query("SELECT email FROM users WHERE id = " . (int) $uid . " LIMIT 1");
    if ($eq && $eq->num_rows > 0) {
        $urow = $eq->fetch_assoc();
        $out['email'] = $urow['email'];
    }

    $has_sv = @$conn->query("SHOW COLUMNS FROM user_lists LIKE 'sync_version'");
    $sel = "SELECT creators" . (($has_sv && $has_sv->num_rows > 0) ? ", sync_version" : "") . " FROM user_lists WHERE user_id = " . (int) $uid . " LIMIT 1";
    $lr = @$conn->query($sel);
    if ($lr && $lr->num_rows > 0) {
        $lrow = $lr->fetch_assoc();
        $decoded = json_decode($lrow['creators'], true);
        $out['creators'] = is_array($decoded) ? count($decoded) : 0;
        $out['creators_bytes'] = strlen((string) $lrow['creators']);
        if (isset($lrow['sync_version'])) {
            $out['row_sync_version'] = (int) $lrow['sync_version'];
        }
    }

    // row_key is urlencode(col) . '=' . urlencode(val) -- see sync_log.php.
    $row_key = 'user_id=' . urlencode((string) $uid);
    $esc = $conn->real_escape_string($row_key);
    $cq = @$conn->query(
        "SELECT operation, sync_version, changed_at"
        . " FROM sync_changelog"
        . " WHERE table_name = 'user_lists' AND row_key = '" . $esc . "'"
        . " AND origin_site = '" . $conn->real_escape_string(sync_detect_site()) . "'"
        . " AND (synced_to IS NULL OR synced_to = '')"
        . " ORDER BY id DESC LIMIT 20");
    if ($cq) {
        while ($crow = $cq->fetch_assoc()) {
            $out['pending_changelog']++;
            $out['pending_operations'][] = $crow['operation'];
            $out['pending_versions'][] = (int) $crow['sync_version'];
            if ($out['last_queued_at'] === null || $crow['changed_at'] > $out['last_queued_at']) {
                $out['last_queued_at'] = $crow['changed_at'];
            }
        }
    }

    return $out;
}

$results = array();

foreach ($dbs as $dbname) {
    $db_result = array(
        'database' => $dbname,
        'site'     => sync_detect_site(),
    );

    $creds = sync_get_db_creds($dbname);
    $conn_user = ($creds !== null) ? $creds[0] : $db_user;
    $conn_pass = ($creds !== null) ? $creds[1] : $db_pass;
    $conn = @new mysqli($db_host, $conn_user, $conn_pass, $dbname);
    if ($conn->connect_error) {
        $db_result['error'] = 'Connection failed: ' . $conn->connect_error;
        $results[] = $db_result;
        continue;
    }
    $conn->set_charset('utf8mb4');

    $has_lists = @$conn->query("SHOW TABLES LIKE 'user_lists'");
    if (!$has_lists || $has_lists->num_rows === 0) {
        $db_result['error'] = 'user_lists table not present on this database';
        $results[] = $db_result;
        $conn->close();
        continue;
    }

    $ids = array();
    if ($user_id >= 0) {
        $ids[] = $user_id;
    } else {
        $top = @$conn->query("SELECT user_id FROM user_lists ORDER BY CHAR_LENGTH(creators) DESC LIMIT 25");
        if ($top) {
            while ($trow = $top->fetch_assoc()) {
                $ids[] = (int) $trow['user_id'];
            }
        }
    }

    $lists = array();
    for ($i = 0; $i < count($ids); $i++) {
        $lists[] = _diag_list_row($conn, $ids[$i]);
    }
    $db_result['user_lists'] = $lists;

    // Changelog totals: what an exporter still has to ship from this host.
    $chg = @$conn->query(
        "SELECT COUNT(*) AS rows_total,"
        . " SUM(CASE WHEN synced_to IS NULL OR synced_to = '' THEN 1 ELSE 0 END) AS rows_pending"
        . " FROM sync_changelog");
    if ($chg && ($crow = $chg->fetch_assoc())) {
        $db_result['changelog'] = array(
            'rows_total'   => (int) $crow['rows_total'],
            'rows_pending' => (int) $crow['rows_pending'],
        );
    }

    $results[] = $db_result;
    $conn->close();
}

echo json_encode(array('ok' => true, 'results' => $results));
