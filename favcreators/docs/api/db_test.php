<?php
// Diagnostic DB connectivity probe.
// Public response is limited to {"ok":bool,"php":PHP_VERSION}. Detailed fields
// (env state, host, user, db, password length/first chars, connect_err) are
// only returned when the caller presents X-Diag-Token matching FC_DIAG_TOKEN
// (server env var or FC_DIAG_TOKEN= line in the sibling .env). See issue #2269.
header('Content-Type: application/json');
mysqli_report(MYSQLI_REPORT_OFF);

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

function read_env_key($key) {
    $f = dirname(__FILE__) . '/.env';
    if (!file_exists($f)) return null;
    foreach (preg_split('/\r?\n/', file_get_contents($f)) as $line) {
        $line = trim($line);
        if (!$line || $line[0] === '#') continue;
        $eq = strpos($line, '=');
        if ($eq === false) continue;
        if (trim(substr($line, 0, $eq)) !== $key) continue;
        $v = trim(substr($line, $eq + 1));
        $len = strlen($v);
        if ($len >= 2 && $v[0] === '"' && $v[$len-1] === '"') return substr($v, 1, -1);
        if ($len >= 2 && $v[0] === "'" && $v[$len-1] === "'") return substr($v, 1, -1);
        return $v;
    }
    return null;
}

$envFile = dirname(__FILE__) . '/.env';
$env_exists = file_exists($envFile);
$env_readable = $env_exists && is_readable($envFile);

$_h = read_env_key('MYSQL_HOST');
$host = ($_h !== null && $_h !== '') ? $_h : 'localhost';
$_u = read_env_key('MYSQL_USER');
$user = ($_u !== null && $_u !== '') ? $_u : 'ejaguiar1_favcreators';
$_p = read_env_key('MYSQL_PASSWORD');
$pass = ($_p !== null) ? $_p : '';
$_d = read_env_key('MYSQL_DATABASE');
$db   = ($_d !== null && $_d !== '') ? $_d : 'ejaguiar1_favcreators';

$conn = @new mysqli($host, $user, $pass, $db);
$err  = $conn ? $conn->connect_error : 'constructor returned null';

$out = array(
    'ok'  => !$err,
    'php' => PHP_VERSION,
);
if (fc_diag_authorized()) {
    $out['env_exists'] = $env_exists;
    $out['env_readable'] = $env_readable;
    $out['host'] = $host;
    $out['user'] = $user;
    $out['db'] = $db;
    $out['pass_len'] = strlen($pass);
    $out['pass_first3'] = $pass ? substr($pass, 0, 3) . '...' : '(empty)';
    $out['connect_err'] = $err;
}
echo json_encode($out);
