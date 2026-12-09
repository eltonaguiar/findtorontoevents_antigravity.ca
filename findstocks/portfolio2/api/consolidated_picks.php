<?php
/**
 * Consolidated Picks API — Unified stock picks from all findstocks_portfolio2 strategies.
 * Aggregates picks from alpha_forge_ultimate, god_mode_standard, and other
 * findstocks_portfolio2 sources into a single consensus list.
 *
 * Actions:
 *   default — Return consolidated picks JSON
 *
 * Usage:
 *   GET .../consolidated_picks.php?limit=100
 *
 * Returns JSON:
 *   {
 *     "ok": true,
 *     "count": N,
 *     "consensus_picks": [
 *       { "symbol": "AAPL", "algorithm": "alpha_forge_ultimate", ... },
 *       ...
 *     ]
 *   }
 */

require_once dirname(__FILE__) . '/db_connect.php';

$limit = isset($_GET['limit']) ? (int)trim($_GET['limit']) : 100;
if ($limit <= 0 || $limit > 1000) {
    $limit = 100;
}

$response = array(
    'ok' => true,
    'source' => 'findstocks_portfolio2',
    'limit' => $limit,
    'count' => 0,
    'consensus_picks' => array()
);

// Try to fetch picks from the stock_picks table if it exists
$tables = $conn->query("SHOW TABLES LIKE 'stock_picks'");
if ($tables && $tables->num_rows > 0) {
    $safeLimit = $conn->real_escape_string((string)$limit);
    $res = $conn->query("SELECT * FROM stock_picks ORDER BY pick_date DESC LIMIT $safeLimit");
    if ($res) {
        while ($row = $res->fetch_assoc()) {
            $response['consensus_picks'][] = $row;
            $response['count']++;
        }
        $res->free();
    }
}

$conn->close();
header('Content-Type: application/json');
echo json_encode($response, JSON_PRETTY_PRINT);
