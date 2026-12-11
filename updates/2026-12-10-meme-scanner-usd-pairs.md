# Meme scanner: accept `_USD` spot pairs (venue migration), skip perpetuals

**Date:** 2026-12-10
**PR:** follow-up to #1881

## What was examined

After #1881 the live scan still reported `coins_processed: 6`. That looked wrong, so the
upstream feed was checked directly:

```
GET https://api.crypto.com/exchange/v1/public/get-tickers
-> 953 instruments, e.g. ACH_USD, HEMI_USD, COMPUSD-PERP
```

The scanner's crypto.com branch required `_USDT` in the instrument id, which looked like the
cause. **It is not.** Counting with the scanner's own rules against that live payload:

| filter | meme candidates |
|---|---|
| `_USDT` only (current code) | **6** — BONK, DOGE, FLOKI, PEPE, SHIB, WIF |
| `_USDT` + `_USD`, perpetuals skipped | **7** — adds TURBO |

So `coins_processed: 6` is **correct**: the venue simply lists six meme spot pairs matching
`MEME_KEYWORDS`/`TIER1_MEMES`. The count was never the defect; the frozen BTC regime was,
and that is fixed (#1881, live `btc_regime.change` now tracks the market).

## What this change does

- accepts `*_USD` instruments as well as `*_USDT` (the venue is migrating to `_USD`)
- skips `_PERP` / `-PERP` derivatives (411 of the 953 instruments) so leveraged contracts are
  never scored as spot
- keeps the symbol normalisation strict: an instrument id that still contains `_` after the
  quote is stripped is skipped

Net effect today: **one additional candidate (TURBO)**. The value is future-proofing — as
`_USDT` pairs migrate to `_USD` the current filter would silently drop to zero and the scan
would fall back to the six hard-coded Kraken pairs, which is exactly the failure shape that
made this look broken in the first place.

## Verification

- `php -l` on the patched file: no syntax errors (PHP 8.3.37)
- candidate counts computed from the live payload with the scanner's own `MEME_KEYWORDS` /
  `TIER1_MEMES` constants: 6 before, 7 after, no symbol lost (`old - new = {}`)
- perpetual exclusion verified: 411 `*-PERP` instruments dropped

## Honest limit

This does not change the number of coins materially, and it is not a fix for a broken scan.
`coins_processed` stays small because the venue genuinely trades few meme spot pairs; the
scanner's coverage is set by `TIER1_MEMES` + `MEME_KEYWORDS`, not by the venue filter.
