<?php
/**
 * Server-side fetch proxy for live-status and avatar checks. Avoids CORS by fetching on the server.
 * GET ?url=https://example.com/page
 * Returns the response body; on failure returns 502 with empty or error body.
 *
 * Logged-in users may fetch any http(s) URL (unchanged behaviour).
 * Guests may fetch ONLY the hosts in $FC_PROXY_GUEST_HOSTS.
 *
 * Why guests are allowed at all: the client's fetch chain (ds() in the bundle) tries this endpoint
 * first and falls back to public CORS proxies. Those proxies are now unusable - corsproxy.io
 * returns "Anonymous legacy proxy URLs are no longer supported", codetabs returns 521 and
 * thingproxy does not connect - so a guest's live-status check had no working path at all and
 * every kick.com avatar/live lookup failed with 403. Keeping the endpoint session-only meant the
 * guest view was guaranteed broken. The allowlist is what keeps it from being an open proxy:
 * an unauthenticated caller can only reach the handful of hosts the app itself needs.
 */

// This host runs with display_errors on, so a single PHP notice is prepended to the response
// body and corrupts the JSON the client parses. Everything is buffered and discarded, except
// the bytes this script chooses to echo at the end.
ob_start();

header('Content-Type: text/html; charset=utf-8');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Credentials: true');
header('Cache-Control: no-store, max-age=0');

require_once dirname(__FILE__) . '/session_auth.php';

// Hosts a guest may ask this endpoint to fetch. Exact match, or a subdomain of an entry.
$FC_PROXY_GUEST_HOSTS = array(
    'kick.com',
    'decapi.me',
    'unavatar.io',
    'www.google.com',
);

// A guest response is capped; a logged-in user keeps the old behaviour.
$FC_PROXY_GUEST_MAX_BYTES = 512 * 1024;

/**
 * True when $host is allow-listed for guests.
 * Compares case-insensitively and accepts subdomains of an allow-listed name, so
 * "api.kick.com" is covered by "kick.com" but "kick.com.evil.example" is not.
 */
function fc_proxy_guest_host_allowed($host, $allow) {
    $host = strtolower(rtrim($host, '.'));
    if ($host === '') {
        return false;
    }
    foreach ($allow as $allowed) {
        $allowed = strtolower($allowed);
        if ($host === $allowed) {
            return true;
        }
        $suffix = '.' . $allowed;
        if (strlen($host) > strlen($suffix) && substr($host, -strlen($suffix)) === $suffix) {
            return true;
        }
    }
    return false;
}

/**
 * Reject a host that names an IP literal or resolves to a private/loopback/link-local address,
 * so the endpoint cannot be used to reach the host itself or the LAN.
 */
function fc_proxy_host_is_public($host) {
    $host = trim($host, '[]');
    $ip = null;
    if (preg_match('/^\d{1,3}(\.\d{1,3}){3}$/', $host)) {
        $ip = $host;
    } elseif (stripos($host, ':') !== false) {
        $ip = $host; // IPv6 literal
    } else {
        $resolved = gethostbyname($host);
        if ($resolved === $host) {
            return false; // did not resolve
        }
        $ip = $resolved;
    }
    if (stripos($ip, ':') !== false) {
        // IPv6: only reject the obviously-internal forms
        $l = strtolower($ip);
        if ($l === '::1' || strpos($l, 'fe80:') === 0 || strpos($l, 'fc') === 0 || strpos($l, 'fd') === 0) {
            return false;
        }
        return true;
    }
    $parts = explode('.', $ip);
    if (count($parts) !== 4) {
        return false;
    }
    $a = (int) $parts[0];
    $b = (int) $parts[1];
    if ($a === 10 || $a === 127 || $a === 0) {
        return false;
    }
    if ($a === 169 && $b === 254) {
        return false;
    }
    if ($a === 172 && $b >= 16 && $b <= 31) {
        return false;
    }
    if ($a === 192 && $b === 168) {
        return false;
    }
    if ($a >= 224) {
        return false;
    }
    return true;
}

$is_guest = (get_session_user_id() === null);

$url = isset($_GET['url']) ? trim($_GET['url']) : '';
if ($url === '' || !preg_match('#^https?://#i', $url)) {
    header('HTTP/1.1 400 Bad Request');
    exit('Invalid url');
}

$parts = parse_url($url);
if (!$parts || !isset($parts['host']) || $parts['host'] === '') {
    header('HTTP/1.1 400 Bad Request');
    exit('Invalid url');
}
$host = $parts['host'];

if ($is_guest) {
    if (!fc_proxy_guest_host_allowed($host, $FC_PROXY_GUEST_HOSTS)) {
        header('HTTP/1.1 401 Unauthorized');
        exit('Unauthorized');
    }
    if (!fc_proxy_host_is_public($host)) {
        header('HTTP/1.1 403 Forbidden');
        exit('Forbidden host');
    }
}

$body = false;

if (function_exists('curl_init')) {
    $ch = curl_init($url);
    if ($ch) {
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
        curl_setopt($ch, CURLOPT_MAXREDIRS, 5);
        curl_setopt($ch, CURLOPT_TIMEOUT, 12);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 8);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (Windows NT 10.0; rv:109.0) Gecko/20100101 Firefox/119.0');
        // Every optional constant is guarded: on the PHP 5.2 host an undefined
        // CURLOPT_* evaluates to a string, curl_setopt() then emits a warning and returns
        // false, and because display_errors is on that warning text is PREPENDED TO THE
        // RESPONSE BODY - which corrupts the JSON the client is about to parse.
        if (defined('CURLOPT_PROTOCOLS') && defined('CURLPROTO_HTTP') && defined('CURLPROTO_HTTPS')) {
            @curl_setopt($ch, CURLOPT_PROTOCOLS, CURLPROTO_HTTP | CURLPROTO_HTTPS);
        }
        // The size cap is enforced on the returned body below instead of with
        // CURLOPT_MAXFILESIZE, which this host's libcurl does not support.
        $body = curl_exec($ch);
        if ($is_guest) {
            $effective = curl_getinfo($ch, CURLINFO_EFFECTIVE_URL);
            $eh = $effective ? parse_url($effective, PHP_URL_HOST) : null;
            if ($eh === null || !fc_proxy_guest_host_allowed($eh, $FC_PROXY_GUEST_HOSTS) || !fc_proxy_host_is_public($eh)) {
                curl_close($ch);
                while (ob_get_level() > 0) {
                    ob_end_clean();
                }
                header('HTTP/1.1 403 Forbidden');
                exit('Forbidden redirect');
            }
        }
        curl_close($ch);
        if ($is_guest && is_string($body) && strlen($body) > $FC_PROXY_GUEST_MAX_BYTES) {
            $body = substr($body, 0, $FC_PROXY_GUEST_MAX_BYTES);
        }
    }
}

if ($body === false && ini_get('allow_url_fopen')) {
    $opts = array(
        'http' => array(
            'method' => 'GET',
            'header' => "User-Agent: Mozilla/5.0 (Windows NT 10.0; rv:109.0) Gecko/20100101 Firefox/119.0\r\n",
            'timeout' => 12,
            'ignore_errors' => true,
        )
    );
    $ctx = stream_context_create($opts);
    $body = @file_get_contents($url, false, $ctx);
    if ($is_guest && is_string($body) && strlen($body) > $FC_PROXY_GUEST_MAX_BYTES) {
        $body = substr($body, 0, $FC_PROXY_GUEST_MAX_BYTES);
    }
}

if ($body === false) {
    while (ob_get_level() > 0) {
        ob_end_clean();
    }
    header('HTTP/1.1 502 Bad Gateway');
    exit('');
}
// Drop any notice the fetch produced, then emit only the upstream body.
while (ob_get_level() > 0) {
    ob_end_clean();
}
echo $body;
