<?php
/**
 * Ensure creators and user_lists tables exist and guest list is seeded if empty.
 * Included by get_my_creators.php, save_creators.php, sync_creators_table.php.
 * No output — runs automatically so no user action is required.
 *
 * This file is included from the includer's own variable scope, so every local here
 * is a local of the caller. Eight includers (login.php, save_creators.php,
 * save_events.php and the ft_* family) hold their decoded request body in `$data`;
 * assigning `$data` here silently replaced it. login.php then read `$data['email']`,
 * got '', and queried `WHERE email = ''` -> "User not found" for every real account,
 * while login_email.php found the same row. Fixed once before in c56f1af9ee and
 * regressed, so never assign $data here — use $guest_list (see tools check in
 * tests/test_fc_api_include_scope.py).
 */
if (!isset($conn) || !$conn) return;

// Cost guard: this include ran the CREATE TABLE IF NOT EXISTS batch and the seed
// queries on every save_creators.php, login.php and ft_*.php request (~10 DDL
// statements per call on a shared host). Run them at most once per hour per server.
$fc_ensure_stamp = rtrim(sys_get_temp_dir(), '/\\') . '/fc_ensure_tables_' . md5(__FILE__ . '|' . (isset($dbname) ? $dbname : '')) . '.stamp';
if (file_exists($fc_ensure_stamp) && (time() - @filemtime($fc_ensure_stamp)) < 3600) {
    return;
}

$sql_creators = "CREATE TABLE IF NOT EXISTS `creators` (
  `id` varchar(64) NOT NULL,
  `name` varchar(255) NOT NULL,
  `bio` text,
  `avatar_url` varchar(1024) DEFAULT '',
  `category` varchar(128) DEFAULT '',
  `reason` varchar(255) DEFAULT '',
  `tags` text,
  `accounts` text,
  `is_favorite` tinyint(1) DEFAULT 0,
  `is_pinned` tinyint(1) DEFAULT 0,
  `in_guest_list` tinyint(1) DEFAULT 0,
  `guest_sort_order` int DEFAULT 0,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_creators);

$sql_user_lists = "CREATE TABLE IF NOT EXISTS `user_lists` (
  `user_id` int NOT NULL,
  `creators` longtext,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_user_lists);

$sql_users = "CREATE TABLE IF NOT EXISTS `users` (
  `id` int NOT NULL AUTO_INCREMENT,
  `email` varchar(255) NOT NULL,
  `password` varchar(255) DEFAULT NULL,
  `role` varchar(64) DEFAULT 'user',
  `display_name` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `email` (`email`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_users);

$sql_user_saved_events = "CREATE TABLE IF NOT EXISTS `user_saved_events` (
  `user_id` int NOT NULL,
  `event_id` varchar(255) NOT NULL,
  `event_data` longtext,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`user_id`,`event_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_user_saved_events);

// FriendTracker tables
$sql_friendt_friends = "CREATE TABLE IF NOT EXISTS `friendt_friends` (
  `id` varchar(32) NOT NULL,
  `user_id` int NOT NULL,
  `name` varchar(255) NOT NULL,
  `nickname` varchar(255) DEFAULT NULL,
  `birthday` date DEFAULT NULL,
  `how_met` varchar(255) DEFAULT NULL,
  `notes` text,
  `phone` varchar(50) DEFAULT NULL,
  `email` varchar(255) DEFAULT NULL,
  `instagram` varchar(100) DEFAULT NULL,
  `tiktok` varchar(100) DEFAULT NULL,
  `twitter` varchar(100) DEFAULT NULL,
  `snapchat` varchar(100) DEFAULT NULL,
  `linkedin` varchar(255) DEFAULT NULL,
  `other_social` varchar(255) DEFAULT NULL,
  `tags` text,
  `cadence_days` int DEFAULT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_friendt_friends);

$sql_friendt_hangouts = "CREATE TABLE IF NOT EXISTS `friendt_hangouts` (
  `id` varchar(32) NOT NULL,
  `friend_id` varchar(32) NOT NULL,
  `user_id` int NOT NULL,
  `date` date NOT NULL,
  `activity` varchar(255) DEFAULT NULL,
  `notes` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `friend_id` (`friend_id`),
  KEY `user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_friendt_hangouts);

$sql_friendt_events = "CREATE TABLE IF NOT EXISTS `friendt_events` (
  `id` varchar(32) NOT NULL,
  `user_id` int NOT NULL,
  `name` varchar(255) NOT NULL,
  `type` varchar(50) DEFAULT 'hangout',
  `date` date NOT NULL,
  `time` time DEFAULT NULL,
  `location` varchar(255) DEFAULT NULL,
  `description` text,
  `invite_by_tags` text,
  `invited_friends` text,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci";
$conn->query($sql_friendt_events);

// Test-user seeding removed: production must not create accounts with known
// passwords ('bob'/'bob', 'johndoe'/'password123') or sample FriendTracker rows.

$need_seed = false;
$r = $conn->query("SELECT creators FROM user_lists WHERE user_id = 0");
if (!$r || $r->num_rows === 0) {
    $need_seed = true;
} else {
    $row = $r->fetch_assoc();
    // $guest_list, not $data: $data is the caller's request body.
    $guest_list = json_decode($row['creators'], true);
    if (!is_array($guest_list) || count($guest_list) === 0) $need_seed = true;
}

if ($need_seed) {
    $json_file = dirname(__FILE__) . '/initial_creators.json';
    $seed = array();
    if (file_exists($json_file)) {
        $raw = file_get_contents($json_file);
        $seed = json_decode($raw, true);
        if (!is_array($seed)) $seed = array();
    }
    if (count($seed) > 0) {
        $order = 0;
        foreach ($seed as $c) {
            $id = isset($c['id']) ? $conn->real_escape_string($c['id']) : '';
            if ($id === '') continue;
            $name = isset($c['name']) ? $conn->real_escape_string($c['name']) : '';
            $bio = isset($c['bio']) ? $conn->real_escape_string($c['bio']) : '';
            $avatar = isset($c['avatarUrl']) ? $conn->real_escape_string($c['avatarUrl']) : '';
            $cat = isset($c['category']) ? $conn->real_escape_string($c['category']) : '';
            $reason = isset($c['reason']) ? $conn->real_escape_string($c['reason']) : '';
            $tags = isset($c['tags']) ? $conn->real_escape_string(is_string($c['tags']) ? $c['tags'] : json_encode($c['tags'])) : '[]';
            $acc = isset($c['accounts']) ? $conn->real_escape_string(is_string($c['accounts']) ? $c['accounts'] : json_encode($c['accounts'])) : '[]';
            $fav = isset($c['isFavorite']) ? (int)(bool)$c['isFavorite'] : 0;
            $pin = isset($c['isPinned']) ? (int)(bool)$c['isPinned'] : 0;
            $sql = "INSERT INTO creators (id, name, bio, avatar_url, category, reason, tags, accounts, is_favorite, is_pinned, in_guest_list, guest_sort_order)
                VALUES ('$id','$name','$bio','$avatar','$cat','$reason','$tags','$acc',$fav,$pin,1,$order)
                ON DUPLICATE KEY UPDATE name=VALUES(name), bio=VALUES(bio), avatar_url=VALUES(avatar_url), category=VALUES(category), reason=VALUES(reason), tags=VALUES(tags), accounts=VALUES(accounts), is_favorite=VALUES(is_favorite), is_pinned=VALUES(is_pinned), in_guest_list=1, guest_sort_order=VALUES(guest_sort_order)";
            $conn->query($sql);
            $order++;
        }
        $list_json = $conn->real_escape_string(json_encode($seed));
        $conn->query("INSERT INTO user_lists (user_id, creators) VALUES (0, '$list_json') ON DUPLICATE KEY UPDATE creators = '$list_json'");
    }
}

@touch($fc_ensure_stamp);
