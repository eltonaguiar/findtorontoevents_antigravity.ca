# Meme scanner: shared cache, wrong Kraken key, X-stripping, and a bogus change formula

**Date:** 2026-12-10
**File:** `findcryptopairs/api/meme_scanner_fixed.php`
**PR:** #1881 (issue #1879)

## What was broken

The live endpoint returned, for every scan:

```json
{"ok":true,"version":"2.2-FIXED-PHP52","coins_processed":6,"winners_found":0,
 "btc_regime":{"regime":"chop","penalty":5,"change":0},"elapsed_sec":0.018,
 "fixes_applied":{"real_market_data":true,...}}
```

Six coins and eight milliseconds is not a market scan, and `change: 0` never moved.

## Four defects

1. **One cache file for every caller.** `fetchWithFailover()` cached to
   `/tmp/meme_scanner_cache.json` regardless of which endpoints it was asked for.
   `getBTCRegime()` (BTC only, timeout 10) runs first inside `scanMemeCoins()` and caches
   its small payload; the scan then reads that file for 300 s instead of the market.
   Fixed: cache key = `md5` of the URL set.

2. **Wrong Kraken key.** `getBTCRegime()` requests `pair=XBTUSDT` but only looked for
   `$data['result']['XXBTZUSD']` (the USD pair), so `$change24h` stayed 0 and the regime was
   permanently `chop`. Fixed: resolve whichever key contains `XBT`/`BTC`.

3. **Bogus change formula — found while testing fix 2.** With the key fixed, the canned
   payload produced `change = 9200000`, i.e. `$ticker['p'][1] * 100`. Kraken's `p` is the
   24 h volume-weighted average *price*, not a change, so the "fixed" code would have pinned
   the regime at `bull` instead of `chop`. Fixed: `(close - open) / open * 100` using
   `$ticker['o']`, matching the formula the Kraken branch of `scanMemeCoins()` already used.

4. **Symbol mangling.** `str_replace(array('XBT','ZUSD','USD','USDT','X'), '', $pair)` strips
   `X` from anywhere (`XRP`→`RP`, `XLM`→`LM`) and removes `USD` before `USDT`
   (`PEPEUSDT`→`PEPET`). Replaced with `normalizeKrakenPair()`.

## Verification

Portable PHP 8.3.37 CLI (Windows, curl+openssl enabled), run against the **patched file**:

| Check | Result |
|---|---|
| `php -l` | No syntax errors |
| `normalizeKrakenPair()` on 9 pairs | 9/9 pass (XXBTZUSD→BTC, XBTUSDT→BTC, PEPEUSDT→PEPE, XRPUSD→XRP, XLMUSD→XLM, XDGUSD→DOGE, SHIBUSD→SHIB, BONKUSDT→BONK, PEPEUSD→PEPE) |
| Cache isolation, real `fetchWithFailover()` against a local HTTP server | two distinct cache files, `{"a":1}` and `{"b":2}` never cross-contaminate |
| `getBTCRegime()` with a Kraken-shaped `XBTUSDT` payload | resolves the key; regime follows the data |

Regime table from the patched function:

```
open=90500 -> change=+0.81  -> chop
open=99000 -> change=-7.84  -> bear
open=85000 -> change=+7.33  -> bull
```

## Deployment

`meme-scanner-v2.yml` deploys this file hourly (`29 * * * *`), so the change reaches the
server on the next hourly run. After that the scan should report `coins_processed` in the
hundreds and a non-zero `btc_regime.change`.

## Still open (not this file)

`meme_scanner.php?action=stats` returns no `data_freshness` key, so the workflow's gate
cannot pass on runs scheduled `6-59/10` regardless of real freshness — tracked in #1879.
