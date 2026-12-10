<?php

// ---------------------------------------------------------------------------
// PHP 5.2 compatibility (2026-12-10). findtorontoevents.ca and tdotevent.ca run
// PHP 5.2.17, and tdotevent.ca's build has no mysqli extension at all - the guard
// below then reported db:"unavailable" for a host that reaches the database fine
// over ext/mysql. These wrappers exist only when the real functions are missing.
if (!function_exists('mysqli_connect')) {
    function mysqli_connect($h, $u, $p, $db = '') {
        $link = @mysql_connect($h, $u, $p);
        if (!$link) { return false; }
        if ($db !== '' && !@mysql_select_db($db, $link)) { return false; }
        return $link;
    }
    function mysqli_connect_error() { return mysql_error(); }
    function mysqli_query($link, $sql) { return @mysql_query($sql, $link); }
    function mysqli_fetch_assoc($r) { return mysql_fetch_assoc($r); }
    function mysqli_fetch_row($r) { return mysql_fetch_row($r); }
    function mysqli_affected_rows($link) { return mysql_affected_rows($link); }
    function mysqli_real_escape_string($link, $s) { return mysql_real_escape_string($s, $link); }
    function mysqli_error($link) { return mysql_error($link); }
    function mysqli_close($link) { return mysql_close($link); }
}
// ---------------------------------------------------------------------------
/**
 * Rapid Validation Signal Engine API
 * CLAUDECODE_Feb152026
 * 
 * Provides API endpoints for the rapid validation system
 * Uses PHP/mysqli instead of Python (server lacks mysql-connector)
 * PHP 5.2 Compatible Version
 */

// --- Fail parseably, never fatally (2026-12-10) ---------------------------------
// Both hosts run PHP 8.3 but without the mysqli extension in at least one case, and
// with http_response_code unavailable on another. An uncaught fatal with
// display_errors=off produced an EMPTY body and HTTP 500, so the GitHub workflow saw
// "Status response (unparseable):" and exited 1 with no diagnosis.
function rv_emit($payload, $code) {
    if (!headers_sent()) {
        header('Content-Type: application/json');
        if (function_exists('http_response_code')) {
            @http_response_code($code);
        } else {
            @header('HTTP/1.1 ' . $code . ' Error');
        }
    }
    echo json_encode($payload);
}
function rv_shutdown() {
    $e = error_get_last();
    if ($e && in_array($e['type'], array(E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR), true)) {
        rv_emit(array('ok' => false, 'error' => 'fatal: ' . $e['message'],
                      'at' => basename($e['file']) . ':' . $e['line']), 500);
    }
}
register_shutdown_function('rv_shutdown');
// -------------------------------------------------------------------------------

header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');

$action = isset($_GET['action']) ? $_GET['action'] : 'status';
$key = isset($_GET['key']) ? $_GET['key'] : '';

// Auth required for non-status actions
if ($action !== 'status' && (!isset($_ENV['SM_ADMIN_KEY']) || $key !== $_ENV['SM_ADMIN_KEY'])) {
    rv_emit(array('ok' => false, 'error' => 'Unauthorized'), 401);
    exit;
}

// Database credentials
// Prefer a deployment-supplied db_config.php (the .net workflow writes one with the
// GoDaddy localhost credentials). Until 2026-12-10 neither endpoint included it, so that
// step was a silent no-op and the hardcoded shared-host values were always used.
if (file_exists(dirname(__FILE__) . '/db_config.php')) {
    require_once dirname(__FILE__) . '/db_config.php';
}
$DB_HOST = defined('DB_HOST') ? DB_HOST : 'mysql.50webs.com';
$DB_USER = defined('DB_USER') ? DB_USER : 'ejaguiar1_stocks';
$DB_PASS = defined('DB_PASS') ? DB_PASS : 'stocks';
$DB_NAME = defined('DB_NAME') ? DB_NAME : 'ejaguiar1_stocks';

// Connect to database
if (!function_exists('mysqli_connect')) {
    rv_emit(array('ok' => false, 'error' => 'mysqli extension unavailable on this host',
                  'db' => 'unavailable'), 503);
    exit;
}
// PHP 8.1+ makes mysqli throw on a failed query (mysqli_report defaults to ERROR|STRICT), so the
// `if ($result)` guards below never ran: a table that does not exist in the database this host points
// at killed the whole response as an uncaught fatal. Reporting OFF restores the intended tolerance.
if (function_exists('mysqli_report')) { mysqli_report(MYSQLI_REPORT_OFF); }
$conn = @mysqli_connect($DB_HOST, $DB_USER, $DB_PASS, $DB_NAME);

if (!$conn && $action !== 'status') {
    echo json_encode(array(
        'ok' => false,
        'error' => 'Database connection failed',
        'details' => mysqli_connect_error()
    ));
    exit;
}

// Quality thresholds
$MIN_TRADES = 50;
$MIN_WIN_RATE = 55.0;

switch ($action) {
    case 'status':
        // Get current rankings
        $rankings = array('promoted' => 0, 'testing' => 0, 'eliminated' => 0);
        $total_signals = 0;
        $closed_signals = 0;
        $last_updated = null;
        
        if ($conn) {
            $result = mysqli_query($conn, "SELECT `rank`, COUNT(*) as count FROM rapid_strategy_stats GROUP BY `rank`");
            if ($result) {
                while ($row = mysqli_fetch_assoc($result)) {
                    $rankings[$row['rank']] = (int)$row['count'];
                }
            }
            
            // Get total signals
            $total_result = mysqli_query($conn, "SELECT COUNT(*) as total FROM rapid_signals");
            if ($total_result) {
                $total_row = mysqli_fetch_assoc($total_result);
                $total_signals = (int)$total_row['total'];
            }
            
            // Report when the engine last wrote anything. The workflow's freshness
            // check reads `last_updated` and fails on Never/empty; until 2026-12-10 the
            // status action never returned the key at all, so a healthy engine still
            // failed that check. Deliberately DB-derived (never date('now')), so an
            // idle engine still reports its real age instead of looking fresh.
            $lu = mysqli_query($conn, "SELECT MAX(last_updated) AS lu FROM rapid_strategy_stats");
            if ($lu) {
                $lu_row = mysqli_fetch_assoc($lu);
                if ($lu_row && !empty($lu_row['lu'])) {
                    $last_updated = $lu_row['lu'];
                }
            }
            if ($last_updated === null) {
                $lu2 = mysqli_query($conn, "SELECT MAX(created_at) AS lu FROM rapid_signals");
                if ($lu2) {
                    $lu2_row = mysqli_fetch_assoc($lu2);
                    if ($lu2_row && !empty($lu2_row['lu'])) {
                        $last_updated = $lu2_row['lu'];
                    }
                }
            }

            // Get closed signals
            $closed_result = mysqli_query($conn, "SELECT COUNT(*) as closed FROM rapid_signals WHERE status = 'closed'");
            if ($closed_result) {
                $closed_row = mysqli_fetch_assoc($closed_result);
                $closed_signals = (int)$closed_row['closed'];
            }
        }
        
        // ok must mean "the engine answered from the database". It used to be a
        // hardcoded true, so a host with no DB reported ok:true with all-zero counts.
        echo json_encode(array(
            'ok' => (bool)$conn,
            'db' => $conn ? 'connected' : 'unavailable',
            'initialized' => true,
            'rankings' => $rankings,
            'signals' => array(
                'total' => $total_signals,
                'closed' => $closed_signals
            ),
            'last_updated' => $last_updated,
            'timestamp' => date('Y-m-d H:i:s')
        ));
        break;
        
    case 'validate':
        // Create tables if they don't exist
        $create_signals = "CREATE TABLE IF NOT EXISTS rapid_signals (
            signal_id INT AUTO_INCREMENT PRIMARY KEY,
            strategy_name VARCHAR(100) NOT NULL,
            pair VARCHAR(20) NOT NULL,
            signal_type VARCHAR(10) NOT NULL,
            strength DECIMAL(5,2) NOT NULL,
            entry_price DECIMAL(20,8),
            take_profit DECIMAL(20,8),
            stop_loss DECIMAL(20,8),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status VARCHAR(20) DEFAULT 'open',
            outcome VARCHAR(20) DEFAULT NULL,
            closed_at TIMESTAMP NULL,
            pnl DECIMAL(10,2) DEFAULT NULL,
            INDEX idx_strategy (strategy_name),
            INDEX idx_status (status),
            INDEX idx_created (created_at)
        )";
        mysqli_query($conn, $create_signals);
        
        $create_stats = "CREATE TABLE IF NOT EXISTS rapid_strategy_stats (
            id INT AUTO_INCREMENT PRIMARY KEY,
            strategy_name VARCHAR(100) UNIQUE NOT NULL,
            total_trades INT DEFAULT 0,
            wins INT DEFAULT 0,
            losses INT DEFAULT 0,
            win_rate DECIMAL(5,2) DEFAULT 0,
            avg_pnl DECIMAL(10,2) DEFAULT 0,
            total_pnl DECIMAL(10,2) DEFAULT 0,
            `rank` VARCHAR(20) DEFAULT 'testing',
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_rank (`rank`)
        )";
        mysqli_query($conn, $create_stats);
        
        // Update strategy stats from closed signals
        $update_stats = "INSERT INTO rapid_strategy_stats 
            (strategy_name, total_trades, wins, losses, win_rate, avg_pnl, total_pnl)
            SELECT
                strategy_name,
                COUNT(*) as total_trades,
                SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN outcome = 'loss' THEN 1 ELSE 0 END) as losses,
                ROUND(100.0 * SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) / COUNT(*), 2) as win_rate,
                ROUND(AVG(COALESCE(pnl, 0)), 2) as avg_pnl,
                ROUND(SUM(COALESCE(pnl, 0)), 2) as total_pnl
            FROM rapid_signals
            WHERE status = 'closed' AND outcome IS NOT NULL
            GROUP BY strategy_name
            ON DUPLICATE KEY UPDATE
                total_trades = VALUES(total_trades),
                wins = VALUES(wins),
                losses = VALUES(losses),
                win_rate = VALUES(win_rate),
                avg_pnl = VALUES(avg_pnl),
                total_pnl = VALUES(total_pnl)";
        mysqli_query($conn, $update_stats);
        
        $updated = mysqli_affected_rows($conn);
        
        echo json_encode(array(
            'ok' => true,
            'action' => 'validation_complete',
            'updated_strategies' => $updated,
            'timestamp' => date('Y-m-d H:i:s')
        ));
        break;
        
    case 'rank':
        // Re-rank all strategies based on performance
        // First, mark all as testing
        mysqli_query($conn, "UPDATE rapid_strategy_stats SET `rank` = 'testing'");
        
        // Promote strategies with enough trades and good win rate
        $promote_sql = "UPDATE rapid_strategy_stats 
            SET `rank` = 'promoted' 
            WHERE total_trades >= $MIN_TRADES AND win_rate >= $MIN_WIN_RATE";
        mysqli_query($conn, $promote_sql);
        $promoted = mysqli_affected_rows($conn);
        
        // Eliminate strategies with enough trades but poor win rate
        $eliminate_sql = "UPDATE rapid_strategy_stats 
            SET `rank` = 'eliminated' 
            WHERE total_trades >= $MIN_TRADES AND win_rate < $MIN_WIN_RATE";
        mysqli_query($conn, $eliminate_sql);
        $eliminated = mysqli_affected_rows($conn);
        
        // Get current counts
        $result = mysqli_query($conn, "SELECT `rank`, COUNT(*) as count FROM rapid_strategy_stats GROUP BY `rank`");
        $rankings = array('promoted' => 0, 'testing' => 0, 'eliminated' => 0);
        if ($result) {
            while ($row = mysqli_fetch_assoc($result)) {
                $rankings[$row['rank']] = (int)$row['count'];
            }
        }
        
        echo json_encode(array(
            'ok' => true,
            'action' => 'ranking_complete',
            'changes' => array(
                'promoted' => $promoted,
                'eliminated' => $eliminated
            ),
            'rankings' => $rankings,
            'timestamp' => date('Y-m-d H:i:s')
        ));
        break;
        
    case 'cycle':
        // Run full cycle: validate then rank
        // Step 1: Validate (update stats)
        $update_stats = "INSERT INTO rapid_strategy_stats 
            (strategy_name, total_trades, wins, losses, win_rate, avg_pnl, total_pnl)
            SELECT
                strategy_name,
                COUNT(*) as total_trades,
                SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN outcome = 'loss' THEN 1 ELSE 0 END) as losses,
                ROUND(100.0 * SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) / COUNT(*), 2) as win_rate,
                ROUND(AVG(COALESCE(pnl, 0)), 2) as avg_pnl,
                ROUND(SUM(COALESCE(pnl, 0)), 2) as total_pnl
            FROM rapid_signals
            WHERE status = 'closed' AND outcome IS NOT NULL
            GROUP BY strategy_name
            ON DUPLICATE KEY UPDATE
                total_trades = VALUES(total_trades),
                wins = VALUES(wins),
                losses = VALUES(losses),
                win_rate = VALUES(win_rate),
                avg_pnl = VALUES(avg_pnl),
                total_pnl = VALUES(total_pnl)";
        mysqli_query($conn, $update_stats);
        
        // Step 2: Rank
        mysqli_query($conn, "UPDATE rapid_strategy_stats SET `rank` = 'testing'");
        
        mysqli_query($conn, "UPDATE rapid_strategy_stats 
            SET `rank` = 'promoted' 
            WHERE total_trades >= $MIN_TRADES AND win_rate >= $MIN_WIN_RATE");
        $promoted = mysqli_affected_rows($conn);
        
        mysqli_query($conn, "UPDATE rapid_strategy_stats 
            SET `rank` = 'eliminated' 
            WHERE total_trades >= $MIN_TRADES AND win_rate < $MIN_WIN_RATE");
        $eliminated = mysqli_affected_rows($conn);
        
        // Get final counts
        $result = mysqli_query($conn, "SELECT `rank`, COUNT(*) as count FROM rapid_strategy_stats GROUP BY `rank`");
        $rankings = array('promoted' => 0, 'testing' => 0, 'eliminated' => 0);
        if ($result) {
            while ($row = mysqli_fetch_assoc($result)) {
                $rankings[$row['rank']] = (int)$row['count'];
            }
        }
        
        echo json_encode(array(
            'ok' => true,
            'action' => 'cycle_complete',
            'results' => array(
                'validate' => 'ok',
                'rank' => array(
                    'promoted' => $promoted,
                    'eliminated' => $eliminated
                )
            ),
            'rankings' => $rankings,
            'timestamp' => date('Y-m-d H:i:s')
        ));
        break;
        
    case 'ingest':
        // Accept POST JSON body with closed picks from Rise of the Claw live competition
        $raw = file_get_contents('php://input');
        $payload = json_decode($raw, true);

        if (!$payload || !isset($payload['picks']) || !is_array($payload['picks'])) {
            echo json_encode(array('ok' => false, 'error' => 'Expected JSON body: {"picks": [...]}'));
            break;
        }

        // Ensure tables exist
        $create_signals_i = "CREATE TABLE IF NOT EXISTS rapid_signals (
            signal_id INT AUTO_INCREMENT PRIMARY KEY,
            strategy_name VARCHAR(100) NOT NULL,
            pair VARCHAR(20) NOT NULL,
            signal_type VARCHAR(10) NOT NULL,
            strength DECIMAL(5,2) NOT NULL,
            entry_price DECIMAL(20,8),
            take_profit DECIMAL(20,8),
            stop_loss DECIMAL(20,8),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status VARCHAR(20) DEFAULT 'open',
            outcome VARCHAR(20) DEFAULT NULL,
            closed_at TIMESTAMP NULL,
            pnl DECIMAL(10,4) DEFAULT NULL,
            INDEX idx_strategy (strategy_name),
            INDEX idx_status (status),
            INDEX idx_created (created_at)
        )";
        mysqli_query($conn, $create_signals_i);

        $create_stats_i = "CREATE TABLE IF NOT EXISTS rapid_strategy_stats (
            id INT AUTO_INCREMENT PRIMARY KEY,
            strategy_name VARCHAR(100) UNIQUE NOT NULL,
            total_trades INT DEFAULT 0,
            wins INT DEFAULT 0,
            losses INT DEFAULT 0,
            win_rate DECIMAL(5,2) DEFAULT 0,
            avg_pnl DECIMAL(10,4) DEFAULT 0,
            total_pnl DECIMAL(10,4) DEFAULT 0,
            `rank` VARCHAR(20) DEFAULT 'testing',
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            INDEX idx_rank (`rank`)
        )";
        mysqli_query($conn, $create_stats_i);

        $ingested = 0;
        $skipped  = 0;
        $err_msgs = array();

        foreach ($payload['picks'] as $pick) {
            $strategy   = isset($pick['algorithm']) ? $pick['algorithm'] : '';
            $pair       = isset($pick['symbol'])    ? $pick['symbol']    : '';
            if (!$strategy || !$pair) { $skipped++; continue; }

            $strategy   = mysqli_real_escape_string($conn, substr($strategy, 0, 100));
            $pair       = mysqli_real_escape_string($conn, substr($pair, 0, 20));
            $entry_price = isset($pick['entry_price']) ? (float)$pick['entry_price'] : 0.0;
            $exit_price  = isset($pick['exit_price'])  ? (float)$pick['exit_price']  : 0.0;
            // pnl stored as decimal fraction (e.g. -0.08 = -8%)
            $pnl_raw    = isset($pick['pnl']) ? (float)$pick['pnl'] : 0.0;
            $outcome    = (isset($pick['outcome']) && $pick['outcome'] === 'win') ? 'win' : 'loss';
            // Dates: accept ISO string, fallback to NOW()
            $created_at = isset($pick['entry_date']) ? mysqli_real_escape_string($conn, substr($pick['entry_date'], 0, 19)) : null;
            $closed_at  = isset($pick['exit_date'])  ? mysqli_real_escape_string($conn, substr($pick['exit_date'],  0, 19)) : null;

            // strength: 50 base + (pnl% * 5), clamped 0-100
            $strength = min(100.0, max(0.0, 50.0 + ($pnl_raw * 100 * 5)));

            $ca_sql = $created_at ? "'$created_at'" : 'NOW()';
            $cl_sql = $closed_at  ? "'$closed_at'"  : 'NOW()';
            $ep_sql = $entry_price > 0 ? $entry_price : 'NULL';
            $tp_sql = $exit_price  > 0 ? $exit_price  : 'NULL';

            $ins = "INSERT INTO rapid_signals
                (strategy_name, pair, signal_type, strength, entry_price, take_profit, stop_loss,
                 created_at, status, outcome, closed_at, pnl)
                VALUES (
                    '$strategy', '$pair', 'long', $strength, $ep_sql, $tp_sql, NULL,
                    $ca_sql, 'closed', '$outcome', $cl_sql, $pnl_raw
                )";

            if (mysqli_query($conn, $ins)) {
                $ingested++;
            } else {
                $err_msgs[] = mysqli_error($conn);
                $skipped++;
            }
        }

        // Mini validate+rank cycle after ingestion
        $upd = "INSERT INTO rapid_strategy_stats
            (strategy_name, total_trades, wins, losses, win_rate, avg_pnl, total_pnl)
            SELECT strategy_name,
                COUNT(*) as total_trades,
                SUM(CASE WHEN outcome='win' THEN 1 ELSE 0 END) as wins,
                SUM(CASE WHEN outcome='loss' THEN 1 ELSE 0 END) as losses,
                ROUND(100.0*SUM(CASE WHEN outcome='win' THEN 1 ELSE 0 END)/COUNT(*),2) as win_rate,
                ROUND(AVG(COALESCE(pnl,0)),4) as avg_pnl,
                ROUND(SUM(COALESCE(pnl,0)),4) as total_pnl
            FROM rapid_signals WHERE status='closed' AND outcome IS NOT NULL
            GROUP BY strategy_name
            ON DUPLICATE KEY UPDATE
                total_trades=VALUES(total_trades), wins=VALUES(wins), losses=VALUES(losses),
                win_rate=VALUES(win_rate), avg_pnl=VALUES(avg_pnl), total_pnl=VALUES(total_pnl)";
        mysqli_query($conn, $upd);

        mysqli_query($conn, "UPDATE rapid_strategy_stats SET `rank`='testing'");
        mysqli_query($conn, "UPDATE rapid_strategy_stats SET `rank`='promoted'
            WHERE total_trades >= $MIN_TRADES AND win_rate >= $MIN_WIN_RATE");
        $ingest_promoted = mysqli_affected_rows($conn);
        mysqli_query($conn, "UPDATE rapid_strategy_stats SET `rank`='eliminated'
            WHERE total_trades >= $MIN_TRADES AND win_rate < $MIN_WIN_RATE");
        $ingest_elim = mysqli_affected_rows($conn);

        $res_i = mysqli_query($conn, "SELECT `rank`, COUNT(*) as cnt FROM rapid_strategy_stats GROUP BY `rank`");
        $ingest_rankings = array('promoted' => 0, 'testing' => 0, 'eliminated' => 0);
        if ($res_i) {
            while ($row = mysqli_fetch_assoc($res_i)) {
                $ingest_rankings[$row['rank']] = (int)$row['cnt'];
            }
        }

        echo json_encode(array(
            'ok'       => true,
            'action'   => 'ingest_complete',
            'ingested' => $ingested,
            'skipped'  => $skipped,
            'errors'   => array_unique($err_msgs),
            'cycle'    => array('promoted' => $ingest_promoted, 'eliminated' => $ingest_elim),
            'rankings' => $ingest_rankings,
            'timestamp' => date('Y-m-d H:i:s')
        ));
        break;

    default:
        echo json_encode(array(
            'ok' => false,
            'error' => 'Unknown action. Use: status, validate, rank, cycle, ingest'
        ));
}

if ($conn) {
    mysqli_close($conn);
}
?>
