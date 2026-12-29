<?php
/**
 * Save a user's creator list. Session-protected: only own list (or guest list if admin).
 */
header('Content-Type: application/json; charset=utf-8');
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Credentials: true");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type");
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    exit(0);
}

require_once dirname(__FILE__) . '/session_auth.php';
$session_id = get_session_user_id();
if ($session_id === null) {
    header('HTTP/1.1 401 Unauthorized');
    echo json_encode(array('error' => 'Unauthorized'));
    exit;
}

require_once dirname(__FILE__) . '/db_connect.php';
if (!isset($conn) || !$conn) {
    echo json_encode(array('error' => 'Database not available'));
    exit;
}
require_once dirname(__FILE__) . '/ensure_tables.php';
require_once dirname(__FILE__) . '/db_schema.php';
require_once dirname(__FILE__) . '/sync_log.php';

$input = file_get_contents('php://input');
$data = json_decode($input, true);

if (!$data || !isset($data['creators'])) {
    echo json_encode(array('error' => 'Invalid input'));
    exit;
}

$requested_id = isset($data['user_id']) ? intval($data['user_id']) : $session_id;
if ($requested_id !== $session_id && ($requested_id !== 0 || !is_session_admin())) {
    header('HTTP/1.1 403 Forbidden');
    echo json_encode(array('error' => 'Access denied'));
    exit;
}
$user_id = (int) $requested_id;
$creators = $data['creators'];
if (!is_array($creators))
    $creators = array();

// Deduplicate by id (keep first occurrence) - PHP 5.x safe
$seen = array();
$deduped = array();
foreach ($creators as $c) {
    $id = isset($c['id']) ? $c['id'] : '';
    if ($id === '' || isset($seen[$id])) continue;
    $seen[$id] = true;
    $deduped[] = $c;
}
$creators = $deduped;

// Handles are stored verbatim: a TikTok/Instagram username may contain '.' and '_', and a
// slugifier that turned '.' into '-' is how the real handle @._mahammmm_ ended up stored as
// "-_mahammmm_" (creator id -_mahammmm_-tiktok), which rendered a link to a profile that
// does not exist. So this never rewrites a handle - it only strips the wrapping that users
// paste in: whitespace, a leading '@', or a whole profile URL.
function fc_clean_handle($handle) {
    if (!is_string($handle)) return $handle;
    $s = trim($handle);
    if ($s === '') return $s;
    if (preg_match('~^(?:https?://)?(?:www\.|m\.)?(?:tiktok\.com|instagram\.com|youtube\.com|youtu\.be|kick\.com|twitch\.tv|x\.com|twitter\.com)/(?:@)?([^/?#\s]+)~i', $s, $m)) {
        $s = $m[1];
    }
    while (isset($s[0]) && $s[0] === '@') $s = substr($s, 1);
    return $s;
}
foreach ($creators as $ci => $c) {
    if (!isset($c['accounts']) || !is_array($c['accounts'])) continue;
    foreach ($c['accounts'] as $ai => $a) {
        if (!isset($a['username'])) continue;
        $old = $a['username'];
        $new = fc_clean_handle($old);
        if ($new === $old) continue;
        $creators[$ci]['accounts'][$ai]['username'] = $new;
        if (isset($a['url']) && is_string($a['url']) && $old !== '' && strpos($a['url'], $old) !== false) {
            $creators[$ci]['accounts'][$ai]['url'] = str_replace($old, $new, $a['url']);
        }
    }
}

// Server-side debug log removed: the /tmp file grew without limit and the same facts
// are already recorded in sync_changelog.
$log_entry = date('Y-m-d H:i:s') . " | User $user_id | Saving " . count($creators) . " creators\n";

// Get current DB state before overwriting
$check_query = $conn->query("SELECT creators FROM user_lists WHERE user_id = $user_id");
$current_count = 0;
$current_json = '';
$current_creators = array();
if ($check_query && $check_query->num_rows > 0) {
    $current_row = $check_query->fetch_assoc();
    $current_json = $current_row['creators'];
    $current_creators = json_decode($current_json, true);
    $current_count = is_array($current_creators) ? count($current_creators) : 0;
    $log_entry .= "  DB before: $current_count creators\n";
}

$new_count = count($creators);
$log_entry .= "  New count: $new_count creators\n";

// Safety check: if the new list is drastically smaller (lost >40% of creators and dropped more than 5),
// refuse the write. A stale tab, a partial hydration or a failed fetch produces exactly this shape, and
// accepting it lets one bad client undo a server-side restore within a minute (user 2: 113 -> 50 on
// 2026-12-24 17:50:23). The client gets the authoritative list back so it can reconcile.
if ($current_count > 10 && $new_count > 0 && ($current_count - $new_count) > 5 && $new_count < $current_count * 0.6) {
    $log_entry .= "  REJECTED: Large drop ($current_count -> $new_count). Not writing.\n";
    // Still snapshot the current list so the refusal is auditable and recoverable.
    // Save backup to user_lists_backup table (create if not exists)
    $conn->query("CREATE TABLE IF NOT EXISTS user_lists_backup (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        creators LONGTEXT,
        backed_up_at DATETIME,
        reason VARCHAR(255)
    )");
    $backup_esc = $conn->real_escape_string($current_json);
    $reason = $conn->real_escape_string("Auto-backup: list shrank from $current_count to $new_count");
    $conn->query("INSERT INTO user_lists_backup (user_id, creators, backed_up_at, reason) VALUES ($user_id, '$backup_esc', NOW(), '$reason')");
    // Keep only last 5 backups per user (MySQL-safe: can't subquery same table in DELETE)
    $keep_q = $conn->query("SELECT id FROM user_lists_backup WHERE user_id = $user_id ORDER BY backed_up_at DESC LIMIT 5");
    $keep_ids = array();
    if ($keep_q) { while ($kr = $keep_q->fetch_assoc()) { $keep_ids[] = (int)$kr['id']; } }
    if (count($keep_ids) > 0) {
        $keep_str = implode(',', $keep_ids);
        $conn->query("DELETE FROM user_lists_backup WHERE user_id = $user_id AND id NOT IN ($keep_str)");
    }
    $log_entry .= "  Backup saved. Write refused.\n";
    header('HTTP/1.1 409 Conflict');
    echo json_encode(array(
        'error'         => 'Refusing to shrink list',
        'reason'        => "List would drop from $current_count to $new_count creators",
        'current_count' => $current_count,
        'new_count'     => $new_count,
        'current'       => is_array($current_creators) ? $current_creators : array(),
    ));
    $conn->close();
    exit;
}

// Block completely empty saves for users who had a real list (likely a bug)
if ($new_count === 0 && $current_count > 5) {
    $log_entry .= "  BLOCKED: Refusing to save empty list (DB has $current_count). Likely a frontend bug.\n";
    echo json_encode(array('error' => 'Refusing to save empty list', 'current_count' => $current_count));
    $conn->close();
    exit;
}

// An unchanged list must not cost a 175 KB write. The live-status poller stamps lastChecked /
// isLive / checkLive onto every creator every ~26 s, which changes the array identity but not the
// list: comparing everything else first means a poll-only save becomes a no-op instead of a new
// user_lists version plus a full-size sync_changelog row (user 2 alone wrote 56 rows in 24 min).
// A TikTok CDN avatar URL is re-signed on every live check: the host (p16/p19-common-sign),
// refresh_token, x-signature and x-expires change while the image path stays the same.
// Comparing the raw string turns an idle tab into a full 175 KB write per poll. For the
// comparison only, drop the query string and the pNN- sign-host prefix.
function fc_avatar_compare_key($s) {
    if (!is_string($s) || strpos($s, '://') === false || strpos($s, 'tiktokcdn') === false) return $s;
    $q = strpos($s, '?');
    if ($q !== false) $s = substr($s, 0, $q);
    return preg_replace('~^(https?://)p\\d+-common-sign\\.~', '$1common-sign.', $s);
}

function fc_strip_volatile($value) {
    // Everything the live-status poller rewrites on its own tick. Measured from
    // three consecutive saves 7 s apart (sync_version 848/849/850, 174 KB each):
    // the only differing leaves were lastChecked, statusLastChecked, isLive and
    // accountStatus. A key missing from this list costs a full 175 KB changelog
    // row per poll, so the list is the whole fix.
    $volatile = array(
        'lastChecked' => true, 'isLive' => true, 'checkLive' => true,
        'lastSeen' => true, 'last_seen' => true, 'lastUpdated' => true,
        'liveStatus' => true, 'isChecking' => true,
        'statusLastChecked' => true, 'accountStatus' => true,
    );
    if (is_array($value)) {
        $out = array();
        foreach ($value as $k => $v) {
            if (is_string($k) && isset($volatile[$k])) continue;
            $out[$k] = fc_strip_volatile($v);
        }
        // Compare by content, not by the order the client happened to serialise
        // its keys in; PHP's json_encode preserves insertion order, so a client
        // that rebuilt an object with the same fields in another order would
        // otherwise look like a real change. Sorting a numeric list is a no-op,
        // so a genuine reorder of creators is still detected.
        ksort($out);
        return $out;
    }
    if (is_string($value)) return fc_avatar_compare_key($value);
    return $value;
}

// Keep a fresh signature available: a signed TikTok CDN avatar URL expires ~42 h after
// capture. While the stored one is valid for more than 12 h, a re-signed URL of the same
// image is treated as unchanged (fc_avatar_compare_key). Inside the last 12 h the next
// poll's fresh signature is allowed to write, so stored avatars never expire.
// Map: canonical avatar key => earliest stored x-expires for that image.
function fc_collect_avatar_expiry($value, &$map) {
    if (is_string($value)) {
        if (strpos($value, 'tiktokcdn') !== false && strpos($value, 'x-expires=') !== false) {
            if (preg_match('~[?&]x-expires=(\\d+)~', $value, $m)) {
                $k = fc_avatar_compare_key($value);
                $e = (int) $m[1];
                if (!isset($map[$k]) || $e < $map[$k]) $map[$k] = $e;
            }
        }
        return;
    }
    if (is_array($value)) {
        foreach ($value as $v) {
            fc_collect_avatar_expiry($v, $map);
        }
    }
}

if ($current_count > 0 && is_array($current_creators) && $current_count === $new_count) {
    if (json_encode(fc_strip_volatile($creators)) === json_encode(fc_strip_volatile($current_creators))) {
        // Re-signed CDN avatar URLs compare equal above. Allow the write only when a
        // stored signature for one of these images is within 12 h of expiry and the
        // incoming payload carries a newer one, so stored avatars never expire.
        $refresh_avatar = false;
        $stored_exp = array();
        $incoming_exp = array();
        fc_collect_avatar_expiry($current_creators, $stored_exp);
        fc_collect_avatar_expiry($creators, $incoming_exp);
        $soon = time() + 43200;
        foreach ($incoming_exp as $ak => $ae) {
            if (isset($stored_exp[$ak]) && $stored_exp[$ak] < $soon && $ae > $stored_exp[$ak]) {
                $refresh_avatar = true;
                break;
            }
        }
        if (!$refresh_avatar) {
            $log_entry .= "  UNCHANGED (only live status differs). No write.\n";
            echo json_encode(array('success' => true, 'unchanged' => true, 'count' => $new_count));
            $conn->close();
            exit;
        }
    }
}


$creators_json = json_encode($creators);
$creators_escaped = $conn->real_escape_string($creators_json);

$query = "INSERT INTO user_lists (user_id, creators) VALUES ($user_id, '$creators_escaped') ON DUPLICATE KEY UPDATE creators = '$creators_escaped'";
if (!$conn->query($query)) {
    $error_msg = $conn->error;
    echo json_encode(array('error' => $error_msg));
    $conn->close();
    exit;
}

// Log to sync changelog (real users only, not guest list)
if ($user_id > 0) {
    $email = sync_get_user_email_local($conn, $user_id);
    $sv_q = $conn->query("SELECT sync_version FROM user_lists WHERE user_id = $user_id LIMIT 1");
    $sv = 1;
    if ($sv_q && $sv_q->num_rows > 0) {
        $sv_row = $sv_q->fetch_assoc();
        $sv = isset($sv_row['sync_version']) ? (int)$sv_row['sync_version'] + 1 : 1;
        $conn->query("UPDATE user_lists SET sync_version = $sv WHERE user_id = $user_id");
    }
    $row_data = array('user_id' => $user_id, 'creators' => $creators_json, 'sync_version' => $sv);
    sync_log_write($conn, 'user_lists', 'UPDATE', array('user_id' => $user_id), $row_data, $email, null);
}

// Only when saving the GUEST list (user_id=0) do we update the global creators table. Normal users (user_id > 0) only update their own user_lists.
if ($user_id === 0) {
    // Ensure selected_avatar_source column exists (migration for existing tables)
    $col_check = $conn->query("SHOW COLUMNS FROM creators LIKE 'selected_avatar_source'");
    if ($col_check && $col_check->num_rows === 0) {
        $conn->query("ALTER TABLE creators ADD COLUMN selected_avatar_source VARCHAR(255) DEFAULT '' AFTER avatar_url");
    }
    $order = 0;
    foreach ($creators as $c) {
        $id = isset($c['id']) ? $c['id'] : '';
        if ($id === '')
            continue;
        $name = isset($c['name']) ? $conn->real_escape_string($c['name']) : '';
        $bio = isset($c['bio']) ? $conn->real_escape_string($c['bio']) : '';
        $avatar_url = isset($c['avatarUrl']) ? $conn->real_escape_string($c['avatarUrl']) : '';
        $sel_avatar_src = isset($c['selectedAvatarSource']) ? $conn->real_escape_string($c['selectedAvatarSource']) : '';
        $category = isset($c['category']) ? $conn->real_escape_string($c['category']) : '';
        $reason = isset($c['reason']) ? $conn->real_escape_string($c['reason']) : '';
        $tags = isset($c['tags']) ? $conn->real_escape_string(is_string($c['tags']) ? $c['tags'] : json_encode($c['tags'])) : '[]';
        $accounts = isset($c['accounts']) ? $conn->real_escape_string(is_string($c['accounts']) ? $c['accounts'] : json_encode($c['accounts'])) : '[]';
        $is_fav = isset($c['isFavorite']) ? (int) (bool) $c['isFavorite'] : 0;
        $is_pinned = isset($c['isPinned']) ? (int) (bool) $c['isPinned'] : 0;
        $id_esc = $conn->real_escape_string($id);
        $sql = "INSERT INTO creators (id, name, bio, avatar_url, selected_avatar_source, category, reason, tags, accounts, is_favorite, is_pinned, in_guest_list, guest_sort_order) 
                VALUES ('$id_esc','$name','$bio','$avatar_url','$sel_avatar_src','$category','$reason','$tags','$accounts',$is_fav,$is_pinned,1,$order) 
                ON DUPLICATE KEY UPDATE name=VALUES(name), bio=VALUES(bio), avatar_url=VALUES(avatar_url), selected_avatar_source=VALUES(selected_avatar_source), category=VALUES(category), reason=VALUES(reason), tags=VALUES(tags), accounts=VALUES(accounts), is_favorite=VALUES(is_favorite), is_pinned=VALUES(is_pinned), in_guest_list=1, guest_sort_order=VALUES(guest_sort_order)";
        $conn->query($sql);
        $order++;
    }
}

echo json_encode(array('status' => 'success'));
$conn->close();
?>