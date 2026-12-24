<?php
/**
 * db_diag_fold_probe.php -- Token-gated, self-cleaning probe of sync_log_write()'s fold.
 * PHP 5.2-safe: no closures, no short array syntax, no ?:, no ??.
 *
 * Why this exists: "each save appends 175 KB to sync_changelog" was fixed by folding
 * a not-yet-exported entry for the same (table_name, row_key, origin_site) instead of
 * queueing a second copy of the whole body. Reading row counts from outside cannot
 * distinguish "folded" from "no save happened", because save_creators.php now
 * short-circuits identical lists before it ever reaches sync_log_write(). So the probe
 * calls the shipped sync_log_write() itself, three times with three DIFFERENT bodies
 * for one probe row key, and reports what the table did:
 *
 *   appending  -> 3 rows, 3 ids, sync_changelog.sync_version 1/2/3 on different rows
 *   folding    -> 1 row,  same id, sync_changelog.sync_version rising on that one id
 *
 * Read-only unless go=1. Touches one synthetic user id that it deletes before and after.
 *
 * Usage:
 *   GET /db_diag_fold_probe.php?token=SECRET&db=ejaguiar1_favcreators&go=1
 */

header('Content-Type: application/json');

$expected_token   = isset($_GET['token']) ? $_GET['token'] : '';
$configured_token = 'SYNC_TOKEN_PLACEHOLDER';

if ($configured_token === '' || $expected_token === '' || $expected_token !== $configured_token) {
    header('HTTP/1.1 403 Forbidden');
    echo json_encode(array('error' => 'Forbidden'));
    exit;
}

$db_user = 'DB_USER_PLACEHOLDER';
$db_pass = 'DB_PASS_PLACEHOLDER';
$requested = isset($_GET['db']) ? $_GET['db'] : 'ejaguiar1_favcreators';
$go = isset($_GET['go']) && $_GET['go'] === '1';

require_once dirname(__FILE__) . '/sync_config.php';

$known_dbs = array_keys(sync_get_user_tables());
if (!in_array($requested, $known_dbs)) {
    echo json_encode(array('error' => 'Invalid db parameter. Use one of: ' . implode(', ', $known_dbs)));
    exit;
}

// One fixed synthetic id per token, so a crashed run's leftovers are found again.
$probe_uid = 990000 + ((int) (abs(crc32($configured_token)) % 9999));

$out = array(
    'ok' => true,
    'site' => sync_detect_site(),
    'php' => phpversion(),
    'database' => $requested,
    'probe_user_id' => $probe_uid,
    'mode' => $go ? 'write' : 'report-only (append &go=1 to run the probe)',
    'require_path' => null,
    'saves' => array(),
    'expected_if_appending' => 3,
    'errors' => array(),
);

// Where the shipped function lives on this host. /fc/api/ is what the API
// endpoints require; /favcreators/api/ is where the hotfix workflow has always
// put it. This script sits in _sync_tmp/, one level under the account root, so
// the docroot is its grandparent; 50webs also serves from public/, so both
// layouts are tried.
$root = dirname(dirname(__FILE__));
$roots = array($root, $root . '/public');
$candidates = array();
foreach ($roots as $r) {
    $candidates[] = $r . '/fc/api/sync_log.php';
    $candidates[] = $r . '/favcreators/api/sync_log.php';
}
$candidates[] = dirname(__FILE__) . '/sync_log.php';

$out['candidates_tried'] = $candidates;
foreach ($candidates as $cand) {
    if (is_file($cand)) {
        $out['require_path'] = $cand;
        break;
    }
}
if ($out['require_path'] === null) {
    echo json_encode($out + array('fatal' => 'sync_log.php not found under any candidate path'));
    exit;
}
// Which sync_log.php this host actually serves. The fold can only be proven on
// the folded file, so the hash and both markers go into the report: the
// workflow prints the repository's hash beside the probe's.
$deployed_src = file_get_contents($out['require_path']);
$out['require_md5'] = md5($deployed_src);
$out['require_bytes'] = strlen($deployed_src);
$out['require_has_fold_marker'] =
    (strpos($deployed_src, 'Coalesce a never-exported entry') !== false);
unset($deployed_src);

// The other half of the fix lives in save_creators.php beside it: an identical
// list must short-circuit before sync_log_write() is reached at all. Reported
// from the deployed copy, because a repo-only guard proves nothing live.
$saver = dirname($out['require_path']) . '/save_creators.php';
$out['save_creators_present'] = is_file($saver);
$out['save_creators_has_unchanged'] = false;
if ($out['save_creators_present']) {
    $saver_src = file_get_contents($saver);
    $out['save_creators_has_unchanged'] =
        (strpos($saver_src, "UNCHANGED (only live status differs)") !== false);
    unset($saver_src);
}

$creds = sync_get_db_creds($requested);
$conn_user = ($creds !== null) ? $creds[0] : $db_user;
$conn_pass = ($creds !== null) ? $creds[1] : $db_pass;

$conn = @new mysqli('localhost', $conn_user, $conn_pass, $requested);
if ($conn->connect_error) {
    echo json_encode(array('error' => 'Connection failed: ' . $conn->connect_error));
    exit;
}
$conn->set_charset('utf8mb4');

// Without the changelog or the list table the probe has nothing to observe; say
// so instead of reporting "0 rows" as if the fold had erased the queue.
$has_chg = $conn->query("SHOW TABLES LIKE 'sync_changelog'");
if (!$has_chg || $has_chg->num_rows === 0) {
    echo json_encode($out + array('fatal' => 'sync_changelog missing on this database'));
    $conn->close();
    exit;
}
$has_lists = $conn->query("SHOW TABLES LIKE 'user_lists'");
if (!$has_lists || $has_lists->num_rows === 0) {
    echo json_encode($out + array('fatal' => 'user_lists missing on this database'));
    $conn->close();
    exit;
}

require_once $out['require_path'];
if (!function_exists('sync_log_write')) {
    echo json_encode($out + array('fatal' => 'sync_log_write() unavailable after require'));
    $conn->close();
    exit;
}

// ---- helpers -------------------------------------------------------------

function _fold_probe_row_key($uid) {
    return 'user_id=' . urlencode((string) $uid);
}

// Deletes ONLY this probe's own writes. Every list row the probe creates carries
// the 'probe-creator-' marker, so a real user's list on the same id (id collision,
// or somebody reusing the synthetic range) is never deleted.
function _fold_probe_cleanup($conn, $uid, $origin) {
    $key = $conn->real_escape_string(_fold_probe_row_key($uid));
    $org = $conn->real_escape_string($origin);
    $conn->query("DELETE FROM sync_changelog WHERE table_name = 'user_lists'"
        . " AND row_key = '" . $key . "' AND origin_site = '" . $org . "'");
    $conn->query("DELETE FROM user_lists WHERE user_id = " . (int) $uid
        . " AND creators LIKE '%probe-creator-%'");
    $has_bak = $conn->query("SHOW TABLES LIKE 'user_lists_backup'");
    if ($has_bak && $has_bak->num_rows > 0) {
        $conn->query("DELETE FROM user_lists_backup WHERE user_id = " . (int) $uid
            . " AND creators LIKE '%probe-creator-%'");
    }
}

// True when the synthetic id is free: no account holds it and no list row that
// the probe did not write holds it.
function _fold_probe_id_is_ours($conn, $uid) {
    $u = $conn->query("SELECT 1 FROM users WHERE id = " . (int) $uid . " LIMIT 1");
    if ($u && $u->num_rows > 0) {
        return false;
    }
    $l = $conn->query("SELECT 1 FROM user_lists WHERE user_id = " . (int) $uid
        . " AND (creators IS NULL OR creators NOT LIKE '%probe-creator-%') LIMIT 1");
    if ($l && $l->num_rows > 0) {
        return false;
    }
    return true;
}

function _fold_probe_state($conn, $uid, $origin) {
    $key = $conn->real_escape_string(_fold_probe_row_key($uid));
    $org = $conn->real_escape_string($origin);
    $st = array('rows' => 0, 'ids' => array(), 'changelog_sv' => array(),
        'changed_at' => array(), 'body_bytes' => array(), 'row_body_bytes' => null);
    $q = $conn->query("SELECT id, sync_version, changed_at, CHAR_LENGTH(row_data) AS b"
        . " FROM sync_changelog WHERE table_name = 'user_lists'"
        . " AND row_key = '" . $key . "' AND origin_site = '" . $org . "' ORDER BY id");
    if ($q) {
        while ($r = $q->fetch_assoc()) {
            $st['rows']++;
            $st['ids'][] = (int) $r['id'];
            $st['changelog_sv'][] = (int) $r['sync_version'];
            $st['changed_at'][] = $r['changed_at'];
            $st['body_bytes'][] = (int) $r['b'];
        }
    }
    $lq = $conn->query("SELECT CHAR_LENGTH(creators) AS b FROM user_lists WHERE user_id = " . (int) $uid . " LIMIT 1");
    if ($lq && $lq->num_rows > 0) {
        $lr = $lq->fetch_assoc();
        $st['row_body_bytes'] = (int) $lr['b'];
    }
    return $st;
}

// Which revision the QUEUED body actually carries. The three probe bodies differ
// only by a 'rev1'/'rev2'/'rev3' suffix, so reading it back proves the fold
// republished the newest list instead of merely bumping a version number.
function _fold_probe_queued_rev($conn, $uid, $origin) {
    $key = $conn->real_escape_string(_fold_probe_row_key($uid));
    $org = $conn->real_escape_string($origin);
    $q = $conn->query("SELECT row_data FROM sync_changelog WHERE table_name = 'user_lists'"
        . " AND row_key = '" . $key . "' AND origin_site = '" . $org . "'"
        . " ORDER BY id DESC LIMIT 1");
    $res = array('rev' => null, 'bytes' => 0);
    if ($q && $q->num_rows > 0) {
        $r = $q->fetch_assoc();
        $res['bytes'] = strlen($r['row_data']);
        if (strpos($r['row_data'], 'rev3') !== false) {
            $res['rev'] = 3;
        } elseif (strpos($r['row_data'], 'rev2') !== false) {
            $res['rev'] = 2;
        } elseif (strpos($r['row_data'], 'rev1') !== false) {
            $res['rev'] = 1;
        }
    }
    return $res;
}

// ---- run -----------------------------------------------------------------

if (!$go) {
    $out['state_before'] = _fold_probe_state($conn, $probe_uid, sync_detect_site());
    echo json_encode($out);
    $conn->close();
    exit;
}

$origin = sync_detect_site();

// Refuse before touching anything if the synthetic id belongs to a real account
// or carries a list the probe did not write. Checked BEFORE the cleanup, so an id
// collision can never be resolved by deleting the other party's data.
if (!_fold_probe_id_is_ours($conn, $probe_uid)) {
    echo json_encode($out + array(
        'fatal' => 'probe user id ' . $probe_uid . ' is in use by a real account or list; refusing'));
    $conn->close();
    exit;
}

// A crashed earlier run leaves its own row behind; that would make the counts
// ambiguous, so clear only our own marker-tagged row.
_fold_probe_cleanup($conn, $probe_uid, $origin);
$out['state_before'] = _fold_probe_state($conn, $probe_uid, $origin);

$has_sv = $conn->query("SHOW COLUMNS FROM user_lists LIKE 'sync_version'");
$has_sv_col = ($has_sv && $has_sv->num_rows > 0);
$out['user_lists_has_sync_version'] = $has_sv_col;

// A body sized like a real user's list: 118 creators of ordinary weight.
function _fold_probe_body($rev) {
    $creators = array();
    for ($i = 0; $i < 118; $i++) {
        $creators[] = array(
            'id' => 'probe-creator-' . $i,
            'name' => 'Probe Creator ' . $i,
            'bio' => str_repeat('b', 220) . ' rev' . $rev,
            'avatarUrl' => 'https://example.invalid/avatars/probe-' . $i . '.png',
            'category' => 'Probe',
            'reason' => 'sync fold probe',
            'tags' => array('probe', 'fold'),
            'accounts' => array(
                array('platform' => 'twitch', 'handle' => 'probe' . $i),
                array('platform' => 'kick', 'handle' => 'probe' . $i),
            ),
            'isFavorite' => ($i % 7 === 0) ? true : false,
            'isPinned' => ($i % 11 === 0) ? true : false,
            'lastChecked' => '2026-12-24T20:00:0' . $rev . 'Z',
            'isLive' => false,
        );
    }
    return $creators;
}

for ($rev = 1; $rev <= 3; $rev++) {
    $creators = _fold_probe_body($rev);
    $json = json_encode($creators);
    $esc = $conn->real_escape_string($json);

    $sv = $rev;
    $upsert_ok = false;
    if ($has_sv_col) {
        $upsert_ok = (bool) $conn->query("INSERT INTO user_lists (user_id, creators, sync_version) VALUES ("
            . (int) $probe_uid . ", '" . $esc . "', " . (int) $rev . ")"
            . " ON DUPLICATE KEY UPDATE creators = VALUES(creators), sync_version = VALUES(sync_version)");
    } else {
        $upsert_ok = (bool) $conn->query("INSERT INTO user_lists (user_id, creators) VALUES ("
            . (int) $probe_uid . ", '" . $esc . "')"
            . " ON DUPLICATE KEY UPDATE creators = VALUES(creators)");
    }
    if (!$upsert_ok) {
        // A failed list write would make the save look folded for the wrong reason:
        // sync_log_write() still queues the body, so say it here rather than leave
        // the caller to infer it from matching byte counts.
        $out['errors'][] = 'save ' . $rev . ': list upsert failed: ' . $conn->error;
    }

    $before = _fold_probe_state($conn, $probe_uid, $origin);
    $row_data = array('user_id' => $probe_uid, 'creators' => $json, 'sync_version' => $sv);
    sync_log_write($conn, 'user_lists', 'UPDATE', array('user_id' => $probe_uid), $row_data, '', $origin);
    $after = _fold_probe_state($conn, $probe_uid, $origin);
    $queued = _fold_probe_queued_rev($conn, $probe_uid, $origin);

    $out['saves'][] = array(
        'revision' => $rev,
        'list_bytes' => strlen($json),
        'rows_before' => $before['rows'],
        'rows_after' => $after['rows'],
        'ids_after' => $after['ids'],
        'changelog_sync_version_after' => $after['changelog_sv'],
        'changed_at_after' => $after['changed_at'],
        'changelog_body_bytes_after' => $after['body_bytes'],
        'queued_body_rev_after' => $queued['rev'],
        'queued_body_bytes_after' => $queued['bytes'],
        'row_body_bytes_after' => $after['row_body_bytes'],
    );
    // Second granularity on changed_at: give each save its own second so a
    // fold is visible as a timestamp that moved on the same id.
    sleep(1);
}

$final = _fold_probe_state($conn, $probe_uid, $origin);
$out['final_state'] = $final;

require_once dirname(__FILE__) . '/fold_probe_verdict.php';
$out['verdict'] = fold_probe_verdict($out['saves'], $final);

_fold_probe_cleanup($conn, $probe_uid, $origin);
$out['cleaned_up'] = _fold_probe_state($conn, $probe_uid, $origin);

echo json_encode($out);
$conn->close();
