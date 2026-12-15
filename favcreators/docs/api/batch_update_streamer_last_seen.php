<?php
/**
 * API endpoint for batch updating streamer last seen status.
 * More efficient for syncing multiple streamers at once.
 * 
 * POST /api/batch_update_streamer_last_seen.php
 * 
 * Request body (JSON):
 * {
 *   "updates": [
 *     {
 *       "creator_id": "creator123",
 *       "creator_name": "StreamerName",
 *       "platform": "twitch",
 *       "username": "streamer_username",
 *       "account_url": "https://twitch.tv/streamer",
 *       "is_live": true,
 *       "stream_title": "Stream Title",
 *       "viewer_count": 1234
 *     }
 *   ],
 *   "checked_by": "user@example.com"
 * }
 */

header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    header('HTTP/1.1 200 OK');
    exit;
}

require_once 'db_connect.php';
require_once 'streamer_last_seen_schema.php';

// Get JSON input
$input = json_decode(file_get_contents('php://input'), true);

if (!$input || !isset($input['updates']) || !is_array($input['updates'])) {
    header('HTTP/1.1 400 Bad Request');
    echo json_encode(array('ok' => false, 'error' => 'Invalid JSON input. Expected { updates: [...] }'));
    exit;
}

$updates = $input['updates'];
$checked_by = isset($input['checked_by']) ? $input['checked_by'] : 'anonymous'; // bound as a parameter below; do not pre-escape

if (count($updates) === 0) {
    echo json_encode(array('ok' => true, 'processed' => 0, 'results' => array()));
    exit;
}

// Limit batch size to prevent abuse
if (count($updates) > 100) {
    header('HTTP/1.1 400 Bad Request');
    echo json_encode(array('ok' => false, 'error' => 'Batch size exceeds maximum of 100'));
    exit;
}

$start_time = microtime(true);
$results = array();
$processed = 0;
$now = date('Y-m-d H:i:s');

$conn->query('START TRANSACTION');  // PHP 5.2 safe: begin_transaction() is 5.5+ (5.2.17 host -> fatal)

try {
    // Prepare statements for reuse
    $check_stmt = $conn->prepare("SELECT id, check_count FROM streamer_last_seen WHERE creator_id = ? AND platform = ?");
    $update_stmt = $conn->prepare("UPDATE streamer_last_seen SET 
        creator_name = ?, username = ?, account_url = ?, is_live = ?, 
        last_checked = ?, last_seen_online = ?, stream_title = ?, viewer_count = ?, 
        check_count = check_count + 1 WHERE id = ?");
    $insert_stmt = $conn->prepare("INSERT INTO streamer_last_seen 
        (creator_id, creator_name, platform, username, account_url, is_live, last_seen_online, last_checked, stream_title, viewer_count, check_count, first_seen_by) 
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)");
    $log_stmt = $conn->prepare("INSERT INTO streamer_check_log 
        (creator_id, creator_name, platform, was_live, checked_by, checked_at, response_time_ms) 
        VALUES (?, ?, ?, ?, ?, ?, 0)");
    
    foreach ($updates as $update) {
        // Validate required fields
        if (!isset($update['creator_id'], $update['creator_name'], $update['platform'], $update['username'])) {
            $results[] = array('error' => 'Missing required fields', 'skipped' => true);
            continue;
        }
        
        $creator_id = $update['creator_id'];
        if (!preg_match('/^[A-Za-z0-9_-]{1,64}$/', $creator_id)) {
            $results[] = array('error' => 'Invalid creator_id: ' . $creator_id, 'skipped' => true);
            continue;
        }
        $creator_name = $update['creator_name'];
        $platform = $update['platform'];
        $username = $update['username'];
        $account_url = isset($update['account_url']) ? $update['account_url'] : '';
        $is_live = !empty($update['is_live']) ? 1 : 0;
        $stream_title = isset($update['stream_title']) ? $update['stream_title'] : '';
        $viewer_count = intval(isset($update['viewer_count']) ? $update['viewer_count'] : 0);
        
        // Check if exists
        $check_stmt->bind_param("ss", $creator_id, $platform);
        $check_stmt->execute();
        // PHP 5.2 safe: mysqli_stmt::get_result() needs mysqlnd (5.3+), so use
        // store_result()/bind_result()/fetch() instead of get_result()->fetch_assoc().
        $check_stmt->store_result();
        $existing = null;
        if ($check_stmt->num_rows > 0) {
            $check_stmt->bind_result($existing_id, $existing_check_count);
            $check_stmt->fetch();
            $existing = array('id' => $existing_id, 'check_count' => $existing_check_count);
        }
        $check_stmt->free_result();
        
        if ($existing) {
            // Update
            $last_seen = $is_live ? $now : null;
            $update_stmt->bind_param("sssisssii", 
                $creator_name, $username, $account_url, $is_live, 
                $now, $last_seen, $stream_title, $viewer_count, $existing['id']
            );
            if (!$update_stmt->execute()) {
                throw new Exception('Update failed: ' . $update_stmt->error);
            }
            $action = 'updated';
            $record_id = $existing['id'];
        } else {
            // Insert
            $last_seen = $is_live ? $now : null;
            $insert_stmt->bind_param("sssssisssis", 
                $creator_id, $creator_name, $platform, $username, $account_url,
                $is_live, $last_seen, $now, $stream_title, $viewer_count, $checked_by
            );
            if (!$insert_stmt->execute()) {
                throw new Exception('Insert failed: ' . $insert_stmt->error);
            }
            $action = 'created';
            $record_id = $conn->insert_id;
        }
        
        // Log
        $log_stmt->bind_param("sssiss", $creator_id, $creator_name, $platform, $is_live, $checked_by, $now);
        if (!$log_stmt->execute()) {
            throw new Exception('Log insert failed: ' . $log_stmt->error);
        }
        
        $results[] = array(
            'creator_id' => $creator_id,
            'platform' => $platform,
            'action' => $action,
            'is_live' => $is_live == 1
        );
        $processed++;
    }
    
    $check_stmt->close();
    $update_stmt->close();
    $insert_stmt->close();
    $log_stmt->close();
    
    // Prune old log entries (keep last 7 days only) — prevents unbounded growth
    $conn->query("DELETE FROM streamer_check_log WHERE checked_at < DATE_SUB(NOW(), INTERVAL 7 DAY)");
    $pruned = $conn->affected_rows;

    $conn->commit();

    $response_time = intval((microtime(true) - $start_time) * 1000);
    
    echo json_encode(array(
        'ok' => true,
        'processed' => $processed,
        'total_received' => count($updates),
        'response_time_ms' => $response_time,
        'checked_by' => $checked_by,
        'results' => $results,
        'log_pruned' => $pruned
    ));
    
} catch (Exception $e) {  // Throwable is PHP 7.0+; everything thrown here is an Exception
    $conn->rollback();
    header('HTTP/1.1 500 Internal Server Error');
    echo json_encode(array('ok' => false, 'error' => 'Batch update failed: ' . $e->getMessage()));
}

$conn->close();
?>