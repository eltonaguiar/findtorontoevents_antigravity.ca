# 2026-12-11 - alias missing secret names to existing slots

## What was broken
Issue #2116: workflows referenced secret names that are not in the repo store
(99/100 slots). Two were slug mismatches against names that already exist:
`X_AI_KEY`/`X_AI_SECONDOP` vs `XAI_API_KEY`, and `CRYPTOSCAN_API_KEY` vs
`CRYPTO_SCAN_KEY`. A comment in secret-scan.yml used `${{ secrets.X }}` which
the census regex counted as a real name.

## What changed
- research-orchestrator.yml: both xAI env vars read `secrets.XAI_API_KEY`
- torontoevent-deploy-riseoftheclaw.yml: CRYPTO_SCAN_KEY
- secret-scan.yml: comment no longer matches `secrets.X`

## Not claimed
GOOGLE_SERCRET_CLOUD has no counterpart in the 99-name store. Remaining
absent names need owner slots. Do not close #2116.

## How verified
GET /actions/secrets listed 99 names including XAI_API_KEY and CRYPTO_SCAN_KEY.
No secret values were read or written.
