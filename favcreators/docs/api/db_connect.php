<?php
// db_connect.php — PHP 5.2 compatible (no anonymous functions, no __DIR__)
error_reporting(0);
ini_set('display_errors', '0');
// PHP 8.1+ defaults mysqli to MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT, so any
// query error throws mysqli_sql_exception; under error_reporting(0) that is a 500
// with an empty body. The API code assumes the pre-8.1 contract (query() returns
// false). Same setting as db_test.php and diag_list_state.php.
if (function_exists('mysqli_report') && defined('MYSQLI_REPORT_OFF')) {
    mysqli_report(MYSQLI_REPORT_OFF);
}
if (!headers_sent()) {
    header('Content-Type: application/json');
}
require_once dirname(__FILE__) . '/db_config.php';

// Create connection
$conn = new mysqli($servername, $username, $password, $dbname);
if ($conn->connect_error) {
    echo json_encode(array('error' => 'Database connection failed: ' . $conn->connect_error));
    exit;
}
?>