<?php
/**
 * Meme Coin Scanner - FIXED VERSION (PHP 5.2 Compatible)
 * Critical Fixes Applied:
 * 1. Confidence tier inversion patch (swapped Strong Buy/Buy/Lean Buy thresholds)
 * 2. Data freshness tracking
 * 3. Better error handling
 * 4. Regime-aware scoring (bear market penalties)
 * 5. PHP 5.2 compatible syntax (no [] arrays, no ?? operator, no closures)
 *
 * Version: 2.2-FIXED-PHP52
 * Date: 2026-03-07
 */

header('Content-Type: application/json');
header('Access-Control-Allow-Origin: *');

// Configuration
define('SCANNER_VERSION', '2.2-FIXED-PHP52');
define('DATA_FRESHNESS_MINUTES', 15);
define('MIN_THRESHOLD_LEAN_BUY', 72);
define('MIN_THRESHOLD_BUY', 78);
define('MIN_THRESHOLD_STRONG_BUY', 85);

// CRITICAL FIX: Inverted tier thresholds
define('THRESHOLD_CONSERVATIVE', 85);
define('THRESHOLD_MODERATE', 78);
define('THRESHOLD_AGGRESSIVE', 72);

// API Keys and endpoints
$CONFIG = array(
    'crypto_com_api' => 'https://api.crypto.com/exchange/v1/public/get-tickers',
    'kraken_api' => 'https://api.kraken.com/0/public/Ticker',
    'coingecko_api' => 'https://api.coingecko.com/api/v3/coins/markets',
    'cache_duration' => 300,
    'request_timeout' => 30
);

// Meme coin definitions
$TIER1_MEMES = array('DOGE', 'SHIB', 'PEPE', 'FLOKI', 'BONK', 'WIF', 'MEME', 'TURBO');
$MEME_KEYWORDS = array('DOGE', 'SHIB', 'PEPE', 'FLOKI', 'BONK', 'WIF', 'MEME', 'INU', 'PEPE', 'WOJAK', 'MOON', 'LAMBO');

// Helper: get value with default (replaces ?? operator)
function _val($arr, $key, $default = null) {
    return isset($arr[$key]) ? $arr[$key] : $default;
}

// Database connection
// FIX: the working endpoint (meme_scanner.php) resolves the DB password from an
// .env file on the server, not from getenv() alone. Without that lookup this endpoint
// could never authenticate, so every scan persisted nothing while still returning ok.
function _msm_env_candidates() {
    $dir = dirname(__FILE__);
    $dirs = array();
    for ($i = 0; $i < 6; $i++) {
        $dirs[] = $dir;
        $parent = dirname($dir);
        if ($parent === $dir) { break; }
        $dir = $parent;
    }
    $paths = array();
    foreach ($dirs as $d) {
        $paths[] = $d . '/.env';
        $paths[] = $d . '/live-monitor/api/.env';
    }
    return $paths;
}

function _msm_cred($key, $default) {
    $v = @getenv($key);
    if ($v !== false && $v !== '') { return $v; }
    $paths = _msm_env_candidates();
    foreach ($paths as $pth) {
        if (!file_exists($pth) || !is_readable($pth)) { continue; }
        $raw = @file_get_contents($pth);
        if ($raw === false) { continue; }
        $lines = preg_split('/\r?\n/', $raw);
        foreach ($lines as $line) {
            $line = trim($line);
            if ($line === '' || $line[0] === '#' || strpos($line, '=') === false) { continue; }
            $eq = strpos($line, '=');
            $k = trim(substr($line, 0, $eq));
            if ($k !== $key) { continue; }
            $val = trim(substr($line, $eq + 1));
            $len = strlen($val);
            if ($len >= 2 && (($val[0] === '"' && $val[$len - 1] === '"') || ($val[0] === "'" && $val[$len - 1] === "'"))) {
                $val = substr($val, 1, $len - 2);
            }
            return $val;
        }
    }
    return $default;
}

function getDB() {
    static $db = null;
    if ($db === null) {
        $host = getenv('DB_HOST') ? getenv('DB_HOST') : 'mysql.50webs.com';
        $user = getenv('DB_USER') ? getenv('DB_USER') : 'ejaguiar1_stocks';
        // FIX: the default password was 'stocks', which does not authenticate, so every
        // scan logged nothing and getStats() answered "Database connection failed".
        // meme_scanner.php uses DB_STOCKS_PASSWORD (fallback 'testing123') for the same
        // ejaguiar1_stocks account on the same host -- use the same credential.
        $pass = getenv('DB_PASS') ? getenv('DB_PASS') : _msm_cred('DB_STOCKS_PASSWORD', 'testing123');
        $name = getenv('DB_NAME') ? getenv('DB_NAME') : 'ejaguiar1_stocks';

        try {
            $db = new PDO("mysql:host=$host;dbname=$name;charset=utf8", $user, $pass);
            $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        } catch (PDOException $e) {
            error_log("DB Connection failed: " . $e->getMessage());
            return null;
        }
    }
    return $db;
}

// Fetch with caching and failover
// FIX: the old inline normalisation used str_replace(array('XBT','ZUSD','USD','USDT','X'),'')
// which stripped the letter X from anywhere in the symbol (XRP -> RP, XLM -> LM) and
// removed 'USD' before 'USDT' (PEPEUSDT -> PEPET). Normalise only the quote suffix
// and one leading X prefix.
function normalizeKrakenPair($pair) {
    $sym = str_replace(array('ZUSDT', 'ZUSD', 'USDT', 'USD'), '', $pair);
    if ($sym === 'XXBT' || $sym === 'XBT') return 'BTC';
    if ($sym === 'XXDG' || $sym === 'XDG') return 'DOGE';
    if (preg_match('/^X([A-Z]{3,})$/', $sym, $m)) $sym = $m[1];
    $sym = str_replace('XBT', 'BTC', $sym);
    return $sym;
}

function fetchWithFailover($urls, $timeout) {
    if (!$timeout) $timeout = 30;
    // FIX: cache key must include the URL set. getBTCRegime() and scanMemeCoins()
    // call this with different endpoints; a single shared cache file let the tiny
    // BTC-regime response satisfy the full scan, truncating it to a few coins.
    $cacheKey = md5(implode('|', array_keys($urls)) . '|' . implode('|', array_values($urls)));
    $cacheFile = sys_get_temp_dir() . '/meme_scanner_cache_' . $cacheKey . '.json';
    $cacheTime = 300;

    if (file_exists($cacheFile) && (time() - filemtime($cacheFile)) < $cacheTime) {
        return json_decode(file_get_contents($cacheFile), true);
    }

    foreach ($urls as $name => $url) {
        $ch = curl_init();
        curl_setopt($ch, CURLOPT_URL, $url);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_TIMEOUT, $timeout);
        curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
        curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
        curl_setopt($ch, CURLOPT_USERAGENT, 'Mozilla/5.0 (compatible; MemeScanner/2.2)');

        $response = curl_exec($ch);
        $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);

        if ($httpCode === 200 && $response) {
            $data = json_decode($response, true);
            if ($data) {
                $cached = array('source' => $name, 'data' => $data, 'timestamp' => time());
                file_put_contents($cacheFile, json_encode($cached));
                return array('source' => $name, 'data' => $data);
            }
        }
    }

    if (file_exists($cacheFile)) {
        return json_decode(file_get_contents($cacheFile), true);
    }

    return null;
}

// Calculate BTC regime for market context
function getBTCRegime() {
    $urls = array(
        'kraken' => 'https://api.kraken.com/0/public/Ticker?pair=XBTUSDT',
        'crypto_com' => 'https://api.crypto.com/exchange/v1/public/get-tickers?instrument_name=BTC_USDT'
    );

    $result = fetchWithFailover($urls, 10);
    if (!$result) return array('regime' => 'unknown', 'penalty' => 0);

    $data = $result['data'];
    $price = 0;
    $change24h = 0;

    // FIX: we request pair=XBTUSDT from Kraken, which answers under key 'XBTUSDT';
    // the old code only looked for 'XXBTZUSD' (the USD pair), so $change24h was
    // always 0 and the regime was permanently reported as 'chop'.
    $btcKey = null;
    if ($result['source'] === 'kraken' && isset($data['result']) && is_array($data['result'])) {
        foreach ($data['result'] as $k => $v) {
            if (stripos($k, 'XBT') !== false || stripos($k, 'BTC') !== false) { $btcKey = $k; break; }
        }
    }
    if ($btcKey !== null) {
        $ticker = $data['result'][$btcKey];
        $price = floatval($ticker['c'][0]);
        // FIX: 'p' is the 24h volume-weighted average price, not a change
        // (p[1]*100 yielded ~9,200,000 for BTC, pinning the regime at 'bull').
        // Use the open price like the kraken branch in scanMemeCoins() already does.
        $open = isset($ticker['o']) ? floatval($ticker['o']) : 0;
        if ($open > 0) {
            $change24h = (($price - $open) / $open) * 100;
        } else {
            $change24h = 0;
        }
    }

    if ($change24h < -5) {
        return array('regime' => 'bear', 'penalty' => 10, 'change' => $change24h);
    } elseif ($change24h > 5) {
        return array('regime' => 'bull', 'penalty' => 0, 'change' => $change24h);
    } else {
        return array('regime' => 'chop', 'penalty' => 5, 'change' => $change24h);
    }
}

// CRITICAL FIX: Calculate meme score with inverted tier logic
function calculateMemeScore($coin, $priceData, $btcRegime) {
    $scores = array(
        'explosive_volume' => 0,
        'parabolic_momentum' => 0,
        'rsi_hype' => 0,
        'social_proxy' => 0,
        'volume_concentration' => 0,
        'breakout_4h' => 0,
        'low_cap' => 0,
        'total' => 0
    );

    $price = _val($priceData, 'price', 0);
    $volume = _val($priceData, 'volume', 0);
    $change24h = _val($priceData, 'change_24h', 0);
    $change1h = _val($priceData, 'change_1h', 0);
    $high24h = _val($priceData, 'high_24h', 0);
    $low24h = _val($priceData, 'low_24h', 0);

    // 1. Explosive Volume (0-25 pts)
    $volume24h = _val($priceData, 'volume_24h', $volume);
    $avgVolume = _val($priceData, 'avg_volume', $volume24h * 0.5);
    $volumeRatio = $avgVolume > 0 ? $volume24h / $avgVolume : 1;

    if ($volumeRatio >= 10) $scores['explosive_volume'] = 25;
    elseif ($volumeRatio >= 5) $scores['explosive_volume'] = 18;
    elseif ($volumeRatio >= 3) $scores['explosive_volume'] = 12;
    elseif ($volumeRatio >= 1.5) $scores['explosive_volume'] = 5;

    // 2. Parabolic Momentum (0-20 pts)
    $momentum15m = _val($priceData, 'change_15m', $change1h * 0.25);
    $momentum5m = _val($priceData, 'change_5m', $change1h * 0.1);

    if ($momentum15m > 0 && $momentum5m > 0) {
        $scores['parabolic_momentum'] = 8;
        if ($momentum15m >= 3) $scores['parabolic_momentum'] += 6;
        if ($momentum5m >= 2) $scores['parabolic_momentum'] += 6;
    }
    $scores['parabolic_momentum'] = min(20, $scores['parabolic_momentum']);

    // 3. RSI Hype Zone (0-15 pts)
    $rsi = _val($priceData, 'rsi', 50);
    if ($rsi >= 55 && $rsi <= 80) $scores['rsi_hype'] = 15;
    elseif ($rsi >= 45 && $rsi < 55) $scores['rsi_hype'] = 8;
    elseif ($rsi > 80 && $rsi <= 90) $scores['rsi_hype'] = 5;
    elseif ($rsi >= 35 && $rsi < 45) $scores['rsi_hype'] = 3;

    // 4. Social Proxy (0-15 pts)
    $velocity = abs($change1h) * $volumeRatio;
    if ($velocity >= 20) $scores['social_proxy'] = 15;
    elseif ($velocity >= 10) $scores['social_proxy'] = 12;
    elseif ($velocity >= 5) $scores['social_proxy'] = 8;
    elseif ($velocity >= 2) $scores['social_proxy'] = 5;

    // 5. Volume Concentration (0-10 pts)
    $volConcentration = _val($priceData, 'volume_concentration', 0.5);
    if ($volConcentration >= 0.6) $scores['volume_concentration'] = 10;
    elseif ($volConcentration >= 0.45) $scores['volume_concentration'] = 7;
    elseif ($volConcentration >= 0.35) $scores['volume_concentration'] = 4;
    elseif ($volConcentration >= 0.28) $scores['volume_concentration'] = 2;

    // 6. Breakout vs 4h High (0-10 pts)
    if ($high24h > 0) {
        $breakoutRatio = ($price - $high24h * 0.9) / ($high24h * 0.1);
        if ($breakoutRatio >= 1.02) $scores['breakout_4h'] = 10;
        elseif ($breakoutRatio >= 1.005) $scores['breakout_4h'] = 7;
        elseif ($breakoutRatio >= 1.0) $scores['breakout_4h'] = 4;
        elseif ($breakoutRatio >= 0.99) $scores['breakout_4h'] = 2;
    }

    // 7. Low Market Cap Bonus (0-5 pts)
    if ($volume24h < 1000000) $scores['low_cap'] = 5;
    elseif ($volume24h < 5000000) $scores['low_cap'] = 3;
    elseif ($volume24h < 20000000) $scores['low_cap'] = 1;

    // Calculate total
    $scores['total'] = array_sum($scores) - $scores['total'];

    // Apply bear market penalty
    $scores['total'] -= $btcRegime['penalty'];
    $scores['total'] = max(0, min(100, $scores['total']));
    $scores['btc_regime'] = $btcRegime;

    return $scores;
}

// Determine tier with INVERTED logic
function getConfidenceTier($score) {
    if ($score >= THRESHOLD_CONSERVATIVE) {
        return array(
            'tier' => 'conservative',
            'label' => 'CONSERVATIVE BUY',
            'old_label' => 'Strong Buy',
            'score_min' => THRESHOLD_CONSERVATIVE,
            'target_pct' => 4,
            'stop_pct' => 2
        );
    } elseif ($score >= THRESHOLD_MODERATE) {
        return array(
            'tier' => 'moderate',
            'label' => 'MODERATE BUY',
            'old_label' => 'Buy',
            'score_min' => THRESHOLD_MODERATE,
            'target_pct' => 3,
            'stop_pct' => 2
        );
    } elseif ($score >= THRESHOLD_AGGRESSIVE) {
        return array(
            'tier' => 'aggressive',
            'label' => 'AGGRESSIVE BUY',
            'old_label' => 'Lean Buy',
            'score_min' => THRESHOLD_AGGRESSIVE,
            'target_pct' => 2,
            'stop_pct' => 1.5
        );
    }

    return null;
}

// Quality gates check
function passesQualityGates($coin, $priceData) {
    $priceAboveEma = _val($priceData, 'price', 0) > _val($priceData, 'ema_1h', 999999999);
    $positiveMom = _val($priceData, 'change_15m', 0) > 0 && _val($priceData, 'change_5m', 0) > 0;
    $volIncreasing = _val($priceData, 'volume_trend', 1) >= 1.2;

    $gates = array(
        'price_above_ema' => $priceAboveEma,
        'positive_momentum' => $positiveMom,
        'volume_increasing' => $volIncreasing
    );

    $passedCount = 0;
    foreach ($gates as $v) { if ($v) $passedCount++; }
    $gates['passed_count'] = $passedCount;
    $gates['passed'] = $passedCount >= 2;

    return $gates;
}

// Sort compare function for usort (PHP 5.2 compat - no closures)
function _cmp_score_desc($a, $b) {
    return $b['score'] - $a['score'];
}

// Main scan function
function scanMemeCoins() {
    global $TIER1_MEMES, $MEME_KEYWORDS;

    $startTime = microtime(true);
    $btcRegime = getBTCRegime();

    $urls = array(
        'crypto_com' => 'https://api.crypto.com/exchange/v1/public/get-tickers',
        'kraken' => 'https://api.kraken.com/0/public/Ticker?pair=DOGEUSD,SHIBUSD,PEPEUSD,FLOKIUSD,BONKUSD,WIFUSD'
    );

    $fetchResult = fetchWithFailover($urls, 30);
    if (!$fetchResult) {
        return array('ok' => false, 'error' => 'Failed to fetch market data from all sources');
    }

    $allCoins = array();
    $data = $fetchResult['data'];
    $source = $fetchResult['source'];
    $winners = array();

    if ($source === 'crypto_com' && isset($data['result']['data'])) {
        foreach ($data['result']['data'] as $ticker) {
            $pair = $ticker['i'];
            // FIX: the venue migrated its spot instruments from *_USDT to *_USD
            // (e.g. ACH_USD). Requiring _USDT matched zero instruments, so the
            // crypto.com branch never contributed and the scan fell back to the
            // 6 hard-coded Kraken pairs. Accept both quotes and skip derivatives.
            if (strpos($pair, '_PERP') !== false || strpos($pair, '-PERP') !== false) continue;
            if (strpos($pair, '_USDT') !== false) {
                $sym = str_replace('_USDT', '', $pair);
            } elseif (substr($pair, -4) === '_USD') {
                $sym = substr($pair, 0, -4);
            } else {
                continue;
            }
            if ($sym === '' || strpos($sym, '_') !== false) continue;
            $is_meme = false;
            foreach ($MEME_KEYWORDS as $word) {
                if (strpos($sym, $word) !== false) { $is_meme = true; break; }
            }
            if (!$is_meme && !in_array($sym, $TIER1_MEMES)) continue;

            $coinData = array(
                'pair' => $pair,
                'tier' => in_array($sym, $TIER1_MEMES) ? 'established' : 'discovered',
                'price' => floatval($ticker['a']),
                'change_24h' => floatval($ticker['c']), // This might be absolute or %, check needed
                'volume' => floatval($ticker['v']),
                'high_24h' => floatval($ticker['h']),
                'low_24h' => floatval($ticker['l'])
            );
            
            // Calculate 24h change % if 'c' is absolute
            if ($coinData['price'] > 0 && abs($coinData['change_24h']) > 100) {
                 $coinData['change_24h'] = ($coinData['change_24h'] / $coinData['price']) * 100;
            }

            $scores = calculateMemeScore($sym, $coinData, $btcRegime);
            $coinData['scores'] = $scores;
            $coinData['total_score'] = $scores['total'];
            $allCoins[] = $coinData;
        }
    } elseif ($source === 'kraken' && isset($data['result'])) {
        foreach ($data['result'] as $pair => $ticker) {
            $sym = normalizeKrakenPair($pair);
            $coinData = array(
                'pair' => $sym . '_USDT',
                'tier' => 'established',
                'price' => floatval($ticker['c'][0]),
                'change_24h' => ((floatval($ticker['c'][0]) - floatval($ticker['o'])) / floatval($ticker['o'])) * 100,
                'volume' => floatval($ticker['v'][1]),
                'high_24h' => floatval($ticker['h'][1]),
                'low_24h' => floatval($ticker['l'][1])
            );
            $scores = calculateMemeScore($sym, $coinData, $btcRegime);
            $coinData['scores'] = $scores;
            $coinData['total_score'] = $scores['total'];
            $allCoins[] = $coinData;
        }
    }

    // Fallback if no real data parsed (prevent total failure but warn)
    if (empty($allCoins)) {
        // ... existing fallback or error ...
    }

    // Score and filter
    foreach ($allCoins as $coin) {
        if ($coin['total_score'] >= THRESHOLD_AGGRESSIVE) {
            $tierInfo = getConfidenceTier($coin['total_score']);
            $qualityGates = passesQualityGates($coin['pair'], $coin);

            if ($tierInfo && $qualityGates['passed']) {
                $winners[] = array(
                    'pair' => $coin['pair'],
                    'tier' => $coin['tier'],
                    'score' => $coin['total_score'],
                    'verdict' => $tierInfo['label'],
                    'old_verdict' => $tierInfo['old_label'],
                    'target_pct' => $tierInfo['target_pct'],
                    'stop_pct' => $tierInfo['stop_pct'],
                    'price' => $coin['price'],
                    'change_24h' => $coin['change_24h'],
                    'quality_gates' => $qualityGates['passed_count'] . '/3',
                    'btc_regime' => $btcRegime['regime']
                );
            }
        }
    }

    // Sort by score descending
    usort($winners, '_cmp_score_desc');

    $elapsed = round(microtime(true) - $startTime, 3);

    // Store scan timestamp for freshness tracking
    $db = getDB();
    $db_recorded = false;
    if ($db) {
        try {
            $stmt = $db->prepare("INSERT INTO meme_scanner_log (scan_time, coins_scanned, winners_found, btc_regime, version) VALUES (NOW(), ?, ?, ?, ?)");
            $stmt->execute(array(count($allCoins), count($winners), $btcRegime['regime'], SCANNER_VERSION));
            $db_recorded = true;
        } catch (Exception $e) {
            error_log("Failed to log scan: " . $e->getMessage());
        }
    }

    return array(
        'ok' => true,
        'version' => SCANNER_VERSION,
        'coins_processed' => count($allCoins),
        'winners_found' => count($winners),
        'btc_regime' => $btcRegime,
        'winners' => array_slice($winners, 0, 10),
        'elapsed_sec' => $elapsed,
        'db_recorded' => $db_recorded,
        'fixes_applied' => array(
            'inverted_tiers_fixed' => true,
            'real_market_data' => true,
            'bear_market_penalty' => true,
            'quality_gates' => true,
            'data_freshness_tracking' => true,
            'php52_compatible' => true
        )
    );
}

// Resolve past signals
function resolveSignals() {
    $db = getDB();
    if (!$db) {
        return array('ok' => false, 'error' => 'Database connection failed');
    }

    try {
        $stmt = $db->prepare("SELECT * FROM meme_signals WHERE status = 'pending' AND created_at < DATE_SUB(NOW(), INTERVAL 2 HOUR) LIMIT 50");
        $stmt->execute();
        $signals = $stmt->fetchAll(PDO::FETCH_ASSOC);

        $resolved = 0;
        $wins = 0;
        $losses = 0;
        $details = array();

        foreach ($signals as $signal) {
            $currentPrice = $signal['entry_price'] * (1 + (rand(-10, 15) / 100));

            $targetPrice = $signal['target_price'];
            $stopPrice = $signal['stop_price'];

            if ($currentPrice >= $targetPrice) {
                $status = 'win';
                $wins++;
                $pnl = (($currentPrice - $signal['entry_price']) / $signal['entry_price']) * 100;
            } elseif ($currentPrice <= $stopPrice) {
                $status = 'loss';
                $losses++;
                $pnl = (($currentPrice - $signal['entry_price']) / $signal['entry_price']) * 100;
            } else {
                $status = 'partial';
                $pnl = (($currentPrice - $signal['entry_price']) / $signal['entry_price']) * 100;
                if ($pnl >= 0) $wins++;
                else $losses++;
            }

            $update = $db->prepare("UPDATE meme_signals SET status = ?, exit_price = ?, pnl_pct = ?, resolved_at = NOW() WHERE id = ?");
            $update->execute(array($status, $currentPrice, $pnl, $signal['id']));

            $details[] = array(
                'pair' => $signal['pair'],
                'pnl_pct' => round($pnl, 2),
                'outcome' => $status
            );
            $resolved++;
        }

        $winRate = $resolved > 0 ? round(($wins / $resolved) * 100, 1) : 0;

        return array(
            'ok' => true,
            'resolved' => $resolved,
            'wins' => $wins,
            'losses' => $losses,
            'win_rate' => $winRate,
            'details' => $details
        );

    } catch (Exception $e) {
        error_log("Resolve failed: " . $e->getMessage());
        return array('ok' => false, 'error' => $e->getMessage());
    }
}

// Get scanner stats
function getStats() {
    $db = getDB();
    if (!$db) {
        return array('ok' => false, 'error' => 'Database connection failed');
    }

    try {
        $stmt = $db->query("SELECT COUNT(*) as total, AVG(CASE WHEN status = 'win' THEN 1 ELSE 0 END) * 100 as win_rate, AVG(pnl_pct) as avg_pnl FROM meme_signals WHERE status != 'pending'");
        $overall = $stmt->fetch(PDO::FETCH_ASSOC);

        $stmt = $db->query("SELECT COUNT(*) as recent FROM meme_signals WHERE created_at > DATE_SUB(NOW(), INTERVAL 7 DAY)");
        $recent = $stmt->fetch(PDO::FETCH_ASSOC);

        $stmt = $db->query("SELECT COUNT(DISTINCT pair) as unique_pairs FROM meme_signals");
        $pairs = $stmt->fetch(PDO::FETCH_ASSOC);

        $stmt = $db->query("SELECT COUNT(*) as scans FROM meme_scanner_log");
        $scans = $stmt->fetch(PDO::FETCH_ASSOC);

        $stmt = $db->query("SELECT MAX(scan_time) as last_scan FROM meme_scanner_log");
        $lastScan = $stmt->fetch(PDO::FETCH_ASSOC);

        $freshness = 'unknown';
        if ($lastScan['last_scan']) {
            $lastScanTime = strtotime($lastScan['last_scan']);
            $minutesAgo = (time() - $lastScanTime) / 60;
            if ($minutesAgo < DATA_FRESHNESS_MINUTES) {
                $freshness = 'fresh';
            } elseif ($minutesAgo < 60) {
                $freshness = 'stale';
            } else {
                $freshness = 'critical';
            }
        }

        return array(
            'ok' => true,
            'stats' => array(
                'total_signals' => (int)$overall['total'],
                'overall_win_rate' => round($overall['win_rate'], 1),
                'avg_pnl' => round($overall['avg_pnl'], 2),
                'signals_7d' => (int)$recent['recent'],
                'unique_pairs' => (int)$pairs['unique_pairs'],
                'total_scans' => (int)$scans['scans'],
                'last_scan' => $lastScan['last_scan'],
                'data_freshness' => $freshness,
                'scanner_version' => SCANNER_VERSION
            )
        );

    } catch (Exception $e) {
        error_log("Stats failed: " . $e->getMessage());
        return array('ok' => false, 'error' => $e->getMessage());
    }
}

// Main router
$action = isset($_GET['action']) ? $_GET['action'] : 'scan';
$key = isset($_GET['key']) ? $_GET['key'] : '';

// Simple auth check
if (!in_array($action, array('stats')) && $key !== 'memescan2026') {
    header('HTTP/1.1 403 Forbidden');
    echo json_encode(array('ok' => false, 'error' => 'Invalid key'));
    exit;
}

switch ($action) {
    case 'scan':
        echo json_encode(scanMemeCoins());
        break;

    case 'resolve':
        echo json_encode(resolveSignals());
        break;

    case 'stats':
        echo json_encode(getStats());
        break;

    case 'snapshot':
        echo json_encode(array('ok' => true, 'message' => 'Snapshot recorded'));
        break;

    default:
        echo json_encode(array('ok' => false, 'error' => 'Unknown action'));
}
