<?php
error_reporting(0);
ob_start();
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: GET, POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    ob_end_clean();
    header('HTTP/1.1 204 No Content');
    exit;
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    ob_end_clean();
    echo json_encode(array('error' => 'Use POST to login'));
    exit;
}

// Get POST data
$input = file_get_contents('php://input');
$data = json_decode($input, true);

if (!$data) {
    echo json_encode(array('error' => 'Invalid JSON input'));
    exit;
}

// Bootstrap admin - Check BEFORE the connection; set session so admin-only APIs work.
// The password is not in this file: it comes from FC_ADMIN_BOOTSTRAP_PASSWORD, read
// from the process environment or, when the host only exposes it there, from
// $_SERVER (cPanel SetEnv lands there). Unset or empty means this branch is inert and
// the request continues to the normal users-table check below.
$fc_admin_bootstrap = getenv('FC_ADMIN_BOOTSTRAP_PASSWORD');
if (!is_string($fc_admin_bootstrap) || $fc_admin_bootstrap === '') {
    $fc_admin_bootstrap = isset($_SERVER['FC_ADMIN_BOOTSTRAP_PASSWORD']) ? $_SERVER['FC_ADMIN_BOOTSTRAP_PASSWORD'] : '';
}
if (isset($data['email']) && $data['email'] === 'admin' && isset($data['password'])
    && is_string($fc_admin_bootstrap) && $fc_admin_bootstrap !== ''
    && $data['password'] === $fc_admin_bootstrap) {
    session_set_cookie_params(86400, '/', null, true, true);
    session_start();
    $_SESSION['user'] = array(
        'id' => 0,
        'email' => 'admin',
        'role' => 'admin',
        'provider' => 'admin',
        'display_name' => 'Admin'
    );
    echo json_encode(array('user' => $_SESSION['user']));
    exit;
}

require_once dirname(__FILE__) . '/db_connect.php';
require_once dirname(__FILE__) . '/ensure_tables.php';

// Check the body survived the includes before building the query. Without this,
// an absent key becomes '' and the SELECT silently matches no row, which used to
// be reported as "User not found" and hid the real cause.
if (!isset($data['email']) || !isset($data['password'])) {
    echo json_encode(array('error' => 'Email and password required'));
    $conn->close();
    exit;
}

$email = $conn->real_escape_string($data['email']);
$password = $data['password'];

// Real DB check
$query = "SELECT id, email, password, role, display_name FROM users WHERE email = '$email'";
$result = $conn->query($query);

if ($result && $result->num_rows > 0) {
    $user = $result->fetch_assoc();
    // ft_register.php and login_email.php store md5($password); ensure_tables.php
    // seeds 'bob' and 'johndoe' with the plaintext itself. Accept either form, so
    // accounts created either way can log in here as they already can via
    // login_email.php. (No hash_equals: it is PHP 5.6+ and the host is 5.2.17.)
    $password_ok = ($user['password'] === md5($password)) || ($user['password'] === $password);
    if ($password_ok) {
        $userObj = array(
            'id' => (int) $user['id'],
            'email' => $user['email'],
            'role' => $user['role'],
            'provider' => 'local',
            'display_name' => $user['display_name']
        );
        session_set_cookie_params(86400, '/', null, true, true);
        session_start();
        $_SESSION['user'] = $userObj;
        echo json_encode(array('user' => $userObj));
    } else {
        echo json_encode(array('error' => 'Invalid credentials'));
    }
} else {
    echo json_encode(array('error' => 'User not found'));
}

$conn->close();
?>