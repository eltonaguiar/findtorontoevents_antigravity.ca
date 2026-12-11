# GHA Tier-4 fix (crypto-winner-scan unmask) — 2026-12-09

## What was broken

`crypto-winner-scan.yml` (6-hourly scanner against the live
`crypto_winners.php` endpoint):

- Every step `continue-on-error: true`, and the producer (Scan) step
  additionally swallowed all failures: API errors printed but exited 0,
  bare `except:` printed "Parse error", and `|| echo "Scan: $RESULT"`
  masked the parser's exit. A dead endpoint produced a green NO-OP —
  the corpus SILENT_FAILURE pattern (provisional stub,
  `crypto-winner-scan__PROVISIONAL.md`).
- Job `timeout-minutes: 5` against up to 165s of curl budgets plus
  parsing; `cancel-in-progress: true` cancelled in-flight scans on
  overlap instead of queueing.
- Scan API key hardcoded in curl URLs (`key=<scan-key>`).

## What changed

- Scan step: removed `continue-on-error`; `set -o pipefail`; API
  error payloads and invalid JSON now `sys.exit(1)` (with
  `except SystemExit: raise` so the explicit exit isn't swallowed
  by the generic handler). Resolve/Stats steps keep
  `continue-on-error` (secondary, read-only endpoints).
- `concurrency.cancel-in-progress: true → false` (queue, don't cancel).
- Job `timeout-minutes: 5 → 10`.
- Scan key moved to env: `CRYPTO_SCAN_KEY: ${{ secrets.CRYPTO_SCAN_KEY }}`
  on Scan and Resolve steps. **Owner action before merge: set the
  `CRYPTO_SCAN_KEY` secret and rotate the key server-side** — there is
  deliberately no literal fallback (Gitleaks PR scan failed on the
  fallback diff, PR #1798 first push); until the secret is set the
  Scan step fails loud by design.

## Verified not needed (checked, already correct on main)

- `blacklist-reconciler`: vacuous-reconciliation fail step already
  present ("Fail if reconciliation is vacuous (mostly NO_LIVE_DATA)",
  exit 1) — corpus SILENT note predates it.
- `self_optimizing_trading`: `self_optimizing_bot.py` hard exit on
  zero market data is documented intent ("so CI fails instead of
  reporting a green no-op", lines 996-1000) — left unchanged.

## Verification

- YAML parse OK; workflow-lint/action-pin/schedule-guard pytest → 60 passed.
- Re-run: `workflow_dispatch` from this branch; Scan step must now
  fail loudly if the endpoint is down (previously green NO-OP).
