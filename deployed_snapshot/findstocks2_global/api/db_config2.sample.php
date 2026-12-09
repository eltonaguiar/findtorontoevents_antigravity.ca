<?php
/**
 * Database configuration for DayTraders Miracle — TEMPLATE, contains no credentials.
 *
 * The deployed file at findstocks2_global/api/db_config2.php holds the password and is
 * deliberately NOT in git. If this template is ever deployed by mistake, it reads
 * DP_DB_PASS from the host environment (getenv is the only portable PHP 5.2 path) and
 * db_connect2.php reports "Database connection failed" instead of connecting as nobody.
 *
 * PHP 5.2 compatible: no short arrays, no closures, no ?? operator.
 */
error_reporting(0);
ini_set('display_errors', '0');

$servername = 'mysql.50webs.com';
$username   = 'stocks';
$password   = getenv('DP_DB_PASS') ? getenv('DP_DB_PASS') : '';
$dbname     = 'ejaguiar1_stocks';
?>
