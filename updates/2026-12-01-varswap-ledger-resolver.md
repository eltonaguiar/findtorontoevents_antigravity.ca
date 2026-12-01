# Variance-swap and put-spread ledger: not resolvable yet, resolver built and verified

## The request

Resolve the two pending ledger rows against the real 2026-12-31 close.

## The answer

**They cannot be resolved.** Today is 2026-12-01; both rows carry `expiry: 2026-12-31`, so the
settling close is 30 days away. Settling now would mean inventing a mark, which is exactly the
failure mode this repo has been burned by before (forged-flat rows, time-exits stamped at entry
price). Both rows are left `pending` and the script refuses to touch them.

## What was built instead

`tools/research/varswap_ledger_resolve.py`, so the settlement is a one-command job rather than
something that depends on remembering to do it:

```
python3 tools/research/varswap_ledger_resolve.py --refresh     # run on/after 2026-12-31
```

Settlement rules, taken from the sealed engine rather than re-derived:

- **Variance swap:** `RV = rv_close(px, as_of, expiry)` — the engine's own function; then
  `pi = (K_eff² − RV) / (2·K_eff)`, `pnl = pi × vega_notional`, `ret = pi / (1.5·K_eff)`.
- **Put spread:** `intrinsic = max(0, K_short − S) − max(0, K_long − S)`;
  `pnl = net_credit − 100·intrinsic`; `ret = pnl / capital`.

## The trap this avoids

`vrp_forward.fetch` returns the cached CSV **without any freshness check**. On 2026-12-31 a naive
resolver would load prices that stop at 2026-11-30 and settle the row against an incomplete window —
silently, with no error, producing a number that looks real. The resolver therefore asserts
`price_series.max() >= expiry` before computing anything and refuses otherwise. Verified by running
it with `--asof 2026-12-31` against the current cache:

```
var_swap_ledger.jsonl  -> blocked: price series ends 2026-11-30, expiry is 2026-12-31
vrp_forward_ledger.jsonl -> blocked: SPY series ends 2026-11-30, expiry is 2026-12-31
```

`--refresh` re-downloads and rewrites the cache, bypassing the stale file.

## Verification

- **Self-test reproduces the sealed engine exactly** over 36 elapsed months (2023-11-30 →
  2026-11-30): `max |resolver RV − engine RV| = 0.000e+00` and `max |resolver pi − engine pi| =
  0.000e+00`. The settlement maths is checked against the engine that produced the strategy's
  historical P&L, not against a reimplementation.
- Put-spread payoff checked at its boundaries (at the short strike → 0, at the long strike → full
  width, at the midpoint → half width, above the short strike → 0); max error 5.7e-14.
- Default run exits 0, writes `research/VAR_SWAP_LEDGER_STATUS.json`, and leaves both ledger files
  byte-identical with `status: pending` and `days_remaining: 30`.
- Staleness guard exercised with `--asof 2026-12-31 --dry-run` as shown above.

## Changed files

- `tools/research/varswap_ledger_resolve.py` (new)
- `research/VAR_SWAP_LEDGER_STATUS.json` (new, current state of both rows)
- `tools/agent_ownership.json` (registered the new paths)

## Not changed

`research/var_swap_ledger.jsonl` and `research/vrp_forward_ledger.jsonl` are untouched — both rows
remain `pending`, `resolves_on: 2026-12-31`.
