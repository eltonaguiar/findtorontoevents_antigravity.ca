<?php
// Debug: find where data files are located.
// Requires X-Diag-Token matching FC_DIAG_TOKEN (server env var or sibling .env);
// returns 404 otherwise. See issue #2269.
header('Content-Type: application/json');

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

if (!fc_diag_authorized()) {
    header('HTTP/1.0 404 Not Found');
    echo json_encode(array('error' => 'Not found'));
    exit;
}

$paths = array(
    '__FILE__' => __FILE__,
    'dirname(__FILE__)' => dirname(__FILE__),
    'DOCUMENT_ROOT' => $_SERVER['DOCUMENT_ROOT'],
    'SERVER_NAME' => $_SERVER['SERVER_NAME'],
);
$candidates = array(
    dirname(__FILE__) . '/../../..',
    dirname(__FILE__) . '/../../../..',
    '/home/www/findtorontoevents.ca',
    $_SERVER['DOCUMENT_ROOT'],
    $_SERVER['DOCUMENT_ROOT'] . '/findtorontoevents.ca',
);
$checks = array();
foreach ($candidates as $base) {
    $real = @realpath($base);
    $checks[$base] = array(
        'real' => $real ? $real : 'N/A',
        'updates_data' => file_exists($base . '/updates/data') ? 'yes' : 'no',
        'antigravity_live' => file_exists($base . '/updates/data/antigravity_ml_live_picks.json') ? 'yes' : 'no',
        'claude_ml' => file_exists($base . '/updates/data/claude_ml_picks.json') ? 'yes' : 'no',
        'tracker' => file_exists($base . '/claude_gainer_ml/tracker') ? 'yes' : 'no',
    );
}
echo json_encode(array('paths' => $paths, 'candidates' => $checks));
