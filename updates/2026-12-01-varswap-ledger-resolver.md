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

## Settlement ladder (added so the pending rows are interpretable)

Every pending row now carries a `settlement_ladder` in `research/VAR_SWAP_LEDGER_STATUS.json`: what the
row pays at each possible outcome. It is not a forecast — it is the settlement table with the outcome
column left blank.

**Variance swap** (K_eff 21.33 vol, $100k vega, $31,995 posted):

| realised vol | pnl | return on capital |
|---|---|---|
| 15 % | +$5,391 | +16.85 % |
| 18 % | +$3,070 | +9.60 % |
| **21.33 % (breakeven)** | $0 | 0.00 % |
| 25 % | −$3,986 | −12.46 % |
| 30 % | −$10,432 | −32.61 % |
| 40 % | −$26,841 | −83.89 % |
| 50 % | −$47,938 | −149.83 % |

**Put spread** (696.78/642.93, $139.64 net credit, $5,400 capital):

| SPY close | pnl | return on capital |
|---|---|---|
| ≥ 696.78 | +$139.64 | +2.59 % |
| 695.38 (breakeven) | $0 | 0.00 % |
| 680 | −$1,538 | −28.49 % |
| 660 | −$3,538 | −65.53 % |
| ≤ 642.93 | −$5,245 | −97.14 % |

The two ladders are the clearest statement of why the put spread was abandoned: it risks **97 % of
capital to make 2.59 %**, a 37:1 risk-to-reward, whereas the variance swap's loss is a linear function
of how wrong the vol forecast was rather than a cliff at a strike.

## Not changed

`research/var_swap_ledger.jsonl` and `research/vrp_forward_ledger.jsonl` are untouched — both rows
remain `pending`, `resolves_on: 2026-12-31`.
