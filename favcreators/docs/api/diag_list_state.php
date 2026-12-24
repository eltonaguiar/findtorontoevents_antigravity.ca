<?php
/**
 * diag_list_state.php -- token-gated read of one user's server-side list state.
 *
 * Why: /fc/api/get_my_creators.php correctly refuses an unauthenticated request
 * for another user's list (403), and .ca session cookies do not carry across to
 * torontoevent.net. So no scriptable channel exists to ask net "how many creators
 * does user 2 actually have, and at which sync_version". This is that channel,
 * behind a token, without relaxing get_my_creators.php.
 *
 *   GET /fc/api/diag_list_state.php?user_id=2
 *   Header: X-Diag-Token: <value of FC_DIAG_TOKEN>
 *
 * Returns creator count parsed from user_lists.creators, that row's sync_version
 * and updated_at, the owning users.email, and -- when sync_changelog exists -- the
 * unsynced changelog rows/bytes still holding this list body. Read-only.
 *
 * Auth reuses the FC_DIAG_TOKEN mechanism of db_test.php / debug_paths.php:
 * server env var first, then the sibling .env. No token configured means every
 * request is refused, and a wrong-length or wrong value is refused before any
 * database work happens.
 *
 * PHP 5.2-safe (findtorontoevents.ca runs 5.2.17): no closures, no short array
 * syntax, no ?:/??, no intdiv/array_column.
 */

header('Content-Type: application/json');
header('Cache-Control: no-store, no-cache, must-revalidate, max-age=0');

function fc_diag_token_expected() {
    $expected = getenv('FC_DIAG_TOKEN');
    if ($expected !== false && $expected !== '') return $expected;
    $f = dirname(__FILE__) . '/.env';
    if (!file_exists($f)) return '';
    foreach (preg_split('/\r?\n/', file_get_contents($f)) as $line) {
        $line = trim($line);
        if (!$line || $line[0] === '#') continue;
        $eq = strpos($line, '=');
        if ($eq === false) continue;
        if (trim(substr($line, 0, $eq)) !== 'FC_DIAG_TOKEN') continue;
        $v = trim(substr($line, $eq + 1));
        $len = strlen($v);
        if ($len >= 2 && ($v[0] === '"' || $v[0] === "'")) $v = substr($v, 1, $len - 2);
        return $v;
    }
    return '';
}

function fc_diag_authorized() {
    $expected = fc_diag_token_expected();
    if ($expected === '') return false;
    $sent = isset($_SERVER['HTTP_X_DIAG_TOKEN']) ? $_SERVER['HTTP_X_DIAG_TOKEN'] : '';
    if ($sent === '' || strlen($sent) !== strlen($expected)) return false;
    return $sent === $expected;
}

// Returns the creator count, or null when the stored body is not a JSON array.
// A null here becomes "parse_error" in the response instead of a count of 0,
// because "no creators" and "unparseable blob" are the two answers a caller
// must be able to tell apart.
function fc_diag_count_creators($raw) {
    if ($raw === null || $raw === '') return 0;
    $decoded = json_decode($raw, true);
    if (!is_array($decoded)) return null;
    return count($decoded);
}

if (!fc_diag_authorized()) {
    header('HTTP/1.1 403 Forbidden');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

$user_id = isset($_GET['user_id']) ? intval($_GET['user_id']) : 2;

// Credentials come from the shared resolver, not a second parser: db_config.php
// already prefers the deployed .env over a stale server env var, accepts the
// DB_* aliases, and unquotes/cleans the password the way every other endpoint
// does. A duplicate here would silently pick a different password one day.
require_once dirname(__FILE__) . '/db_config.php';

mysqli_report(MYSQLI_REPORT_OFF);
$conn = @new mysqli($servername, $username, $password, $dbname);
if (!$conn || $conn->connect_error) {
    header('HTTP/1.1 503 Service Unavailable');
    echo json_encode(array('error' => 'Database unavailable'));
    exit;
}
// utf8, not utf8mb4: findtorontoevents.ca runs PHP 5.2.17 and its MySQL client
// rejects utf8mb4 as an unknown charset.
@$conn->set_charset('utf8');

$out = array(
    'ok'      => true,
    'site'    => isset($_SERVER['HTTP_HOST']) ? $_SERVER['HTTP_HOST'] : '',
    'user_id' => $user_id,
    'database' => isset($dbname) ? $dbname : '',
);

// ── user_lists: the row this diagnostic exists to report ───────────────────────
$has_sv = false;
$cols = $conn->query("SHOW COLUMNS FROM user_lists LIKE 'sync_version'");
if ($cols && $cols->num_rows > 0) $has_sv = true;

$sql = "SELECT creators, updated_at" . ($has_sv ? ", sync_version" : "") . ""
     . " FROM user_lists WHERE user_id = " . (int) $user_id . " LIMIT 1";
$res = @$conn->query($sql);
if ($res && $res->num_rows > 0) {
    $row = $res->fetch_assoc();
    $count = fc_diag_count_creators(isset($row['creators']) ? $row['creators'] : null);
    $out['found'] = true;
    $out['creator_count'] = ($count === null) ? null : $count;
    $out['parse_error'] = ($count === null);
    $out['creators_bytes'] = isset($row['creators']) ? strlen($row['creators']) : 0;
    $out['updated_at'] = isset($row['updated_at']) ? $row['updated_at'] : null;
    $out['sync_version'] = $has_sv && isset($row['sync_version']) ? (int) $row['sync_version'] : null;
} else {
    // Not an error: a user with no saved list is a legitimate state, and saying so
    // is the point of the diagnostic.
    $out['found'] = false;
    $out['parse_error'] = false;
    $out['creator_count'] = 0;
    $out['creators_bytes'] = 0;
    $out['updated_at'] = null;
    $out['sync_version'] = null;
    if ($conn->error !== '') $out['query_error'] = $conn->error;
}

// ── users: which account is this row actually attached to ─────────────────────
$email = null;
$ures = @$conn->query("SELECT email FROM users WHERE id = " . (int) $user_id . " LIMIT 1");
if ($ures && $ures->num_rows > 0) {
    $urow = $ures->fetch_assoc();
    $email = isset($urow['email']) ? $urow['email'] : null;
}
$out['email'] = $email;

// ── sync_changelog: what the export still has to carry for this list ──────────
// The Home-66 backlog question: rows and bytes queued for this row_key that no
// destination has taken yet.
$cl = $conn->query("SHOW TABLES LIKE 'sync_changelog'");
if ($cl && $cl->num_rows > 0) {
    $key = "user_id=" . (int) $user_id;
    $q = "SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(row_data)), 0) AS b FROM sync_changelog"
       . " WHERE table_name = 'user_lists' AND row_key = '" . $conn->real_escape_string($key) . "'"
       . " AND (synced_to IS NULL OR synced_to = '')";
    $cres = @$conn->query($q);
    if ($cres && $cres->num_rows > 0) {
        $crow = $cres->fetch_assoc();
        $out['changelog_unsynced_rows'] = (int) $crow['n'];
        $out['changelog_unsynced_bytes'] = (int) $crow['b'];
    } else {
        $out['changelog_unsynced_rows'] = null;
        $out['changelog_unsynced_bytes'] = null;
        $out['changelog_query_error'] = $conn->error;
    }

    $tot = @$conn->query("SELECT COUNT(*) AS n, COALESCE(SUM(LENGTH(row_data)), 0) AS b FROM sync_changelog"
       . " WHERE (synced_to IS NULL OR synced_to = '')");
    if ($tot && $tot->num_rows > 0) {
        $trow = $tot->fetch_assoc();
        $out['changelog_total_unsynced_rows'] = (int) $trow['n'];
        $out['changelog_total_unsynced_bytes'] = (int) $trow['b'];
    }
} else {
    $out['changelog_unsynced_rows'] = null;
    $out['changelog_unsynced_bytes'] = null;
    $out['changelog_total_unsynced_rows'] = null;
    $out['changelog_total_unsynced_bytes'] = null;
}

$conn->close();
echo json_encode($out);
