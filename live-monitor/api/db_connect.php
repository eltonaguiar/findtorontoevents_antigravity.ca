<?php
/**
 * Database connection for Live Trading Monitor
 * PHP 7/8 compatible — uses mysqli
 *
 * 2026-12-10: a failed connect used to kill the request with an empty 500
 * (PHP 8.1+ raises mysqli_sql_exception, which nothing caught: the JSON
 * header was already sent and the body stayed empty). Every endpoint that
 * includes this file therefore returned "500, 0 bytes", which tells an
 * operator nothing. We now report the failure as JSON with the mysqli
 * error code, and keep the HTTP status distinct from a working response.
 */
header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');

if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    exit;
}

require_once dirname(__FILE__) . '/db_config.php';

// Never let mysqli throw: a thrown exception here terminates PHP with an
// empty body. We want the error in the JSON payload instead.
if (function_exists('mysqli_report')) {
    mysqli_report(MYSQLI_REPORT_OFF);
}

$conn = @new mysqli($servername, $username, $password, $dbname);

if ($conn->connect_errno || $conn->connect_error) {
    // PHP 5.2 has no status-code helper; header() is equivalent here.
    header('HTTP/1.1 503 Service Unavailable');
    echo json_encode(array(
        'ok'         => false,
        'error'      => 'Database connection failed',
        'error_code' => $conn->connect_errno,
    ));
    exit;
}

$conn->set_charset('utf8');
?>
