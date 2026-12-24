<?php
/**
 * Email/password login endpoint
 */
header('Content-Type: application/json; charset=utf-8');
header("Access-Control-Allow-Origin: *");
header("Access-Control-Allow-Methods: POST, OPTIONS");
header("Access-Control-Allow-Headers: Content-Type");
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    exit(0);
}

require_once dirname(__FILE__) . '/db_connect.php';
if (!isset($conn) || !$conn) {
    echo json_encode(array('error' => 'Database not available'));
    exit;
}

$input = file_get_contents('php://input');
$data = json_decode($input, true);

if (!$data || !isset($data['email']) || !isset($data['password'])) {
    echo json_encode(array('error' => 'Email and password required'));
    exit;
}

$email = $conn->real_escape_string($data['email']);
$password = $data['password'];

// Find the row by email, then verify the secret in PHP. The `users` column is mixed:
// ft_register.php stores md5($password), while the seeded and legacy rows hold the
// plaintext itself. Matching "password = md5(...)" in SQL rejected every plaintext
// row, so a real account that login.php accepted still failed here.
$query = $conn->query("SELECT id, email, display_name, password FROM users WHERE email = '$email'");

if (!$query || $query->num_rows === 0) {
    echo json_encode(array('error' => 'Invalid credentials'));
    $conn->close();
    exit;
}

$user = $query->fetch_assoc();
if ($password !== $user['password'] && md5($password) !== $user['password']) {
    echo json_encode(array('error' => 'Invalid credentials'));
    $conn->close();
    exit;
}

echo json_encode(array(
    'id' => intval($user['id']),
    'email' => $user['email'],
    'displayName' => $user['display_name'],
    'provider' => 'email'
));

$conn->close();
?>