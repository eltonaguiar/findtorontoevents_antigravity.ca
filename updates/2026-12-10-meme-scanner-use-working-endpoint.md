# Meme scanner: scan against the endpoint that actually persists

**Date:** 2026-12-10
**Follows:** #1889, #1890

## What the last two PRs established

- #1889 added `db_recorded` to the scan response and corrected the default password → live scan now honestly reports `db_recorded: false`.
- #1890 ported the `.env` credential lookup (`_mc_cred`/`_mc_env_candidates`) → the endpoint now **connects**, and the failure moved from "Database connection failed" to:

```
{"ok":false,"error":"SQLSTATE[42S22]: Column not found: 1054 Unknown column 'status' in 'field list'"}
```

That is a **schema** error: `meme_scanner_fixed.php` reads `meme_signals`/`meme_scanner_log`, but those tables were never provisioned in `ejaguiar1_stocks`. So the fixed endpoint can never record a scan, no matter which credential it uses.

Meanwhile `meme_scanner.php` works against the same host — live call: 113 USDT pairs, 50 CoinGecko memes, tier1 8, deep-analysed 12, 4.56 s — and writes the `mc_*` tables that the **stats step already reads**.

## What changed

`.github/workflows/meme-scanner-v2.yml`, scan step:

1. `ENDPOINTS` order: **original first**, fixed as fallback (it was the reverse).
2. The fallback loop was dead code: `RESULT=$(curl -s ...) && break` breaks on curl's exit status, and `curl -s` exits 0 even when the body is `{"ok":false}`. It now breaks only when the body contains `"ok":true`.

## Verification

- `yaml.safe_load` parses the workflow (jobs: `meme-scan`)
- the scan step's shell extracted and checked with `bash -n` → rc 0
- post-deploy: the scan log should show the original endpoint's fields (`total_usdt_pairs`, `deep_analyzed`) instead of `coins_processed`, and a scan that records a row should advance `mc_scan_log`

## Honest limit

This deliberately drops the "fixed" tier-inversion patch from the live path, because that endpoint cannot persist anything. If the tier logic matters, the correct next step is to provision `meme_signals`/`meme_scanner_log` in `ejaguiar1_stocks` and re-point the workflow — not to keep scanning into a void.
