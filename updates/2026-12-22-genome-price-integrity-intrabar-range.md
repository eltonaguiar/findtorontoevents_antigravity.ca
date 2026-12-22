# 2026-12-22 — Genome price-integrity guard flagged live-priced ledgers (`PRICES_NOT_MARKET`) that hold real quotes

## Symptom

`.github/workflows/genome-price-integrity-guard.yml` (weekly, `43 5 * * 1`) started failing with
`--fail-on-bad` on two ledgers that were not in `tools/genome_price_integrity_baseline.json`:

```
momentum_scalp_picks.json    4h    42   42  14.3%   2.72   61  0.0%  PRICES_NOT_MARKET
mutation_lab_picks.json      4h    32   32   0.0%   1.53   93  0.0%  PRICES_NOT_MARKET
```

Both are produced several times a day (`Momentum scan + outcome check`, `Mutation Lab: evolution`)
and are read by the forward-validation pipeline. Nothing about the generators changed recently;
the guard was simply comparing against the wrong thing.

## Root cause (measured)

`tools/genome_ledger_price_integrity.py` judged each row by comparing its recorded price to the
**close** of the bar containing the row's timestamp:

```python
bt = (int(t.timestamp()) * 1000 // step) * step
i = next((j for j, b in enumerate(bars) if b["timestamp"] == bt), None)
devs.append((price / bars[i]["close"] - 1.0) * 100.0)
```

That is correct for a ledger whose rows are stamped at a bar boundary and priced at that close.
Both of these ledgers instead record the **spot price at the moment of the scan**, at an arbitrary
intra-bar timestamp:

- `genome/mutation_lab/promoter.py` (`generate_live_picks`): `current_price = current_prices.get(symbol, close)`
  from the live ticker, `"timestamp": now.isoformat()`.
- `genome/mutation_lab/momentum_scalp_scanner.py`: `fetch_klines(symbol, interval="1h")`, picks stamped `now`.

The containing bar's close includes price action **after** the timestamp, so a perfectly real quote
can be far from it. Measured on the live ledgers on 2026-12-22:

| Ledger | Rows checked | Within 1 % of 4h close (old test) | Inside 4h bar [low, high] |
|---|---|---|---|
| `mutation_lab_picks.json` | 32 | 0.0 % | 100.0 % |
| `momentum_scalp_picks.json` | 42 | 14.3 % | 100.0 % |

Example (`SOLUSDT`, pick at 22:26 UTC, price 62.2): the 20:00–00:00 4h bar closed at 61.36
(after the pick) and had range [57.88, 62.49]. The price is a real quote inside the bar; the test
compared it to a close that had not happened yet at 22:26.

The earlier `PRICES_NOT_MARKET` reads were also purely an interval mismatch: judged at `1h`,
`mutation_lab_picks.json` was 100 % within 1 % and `momentum_scalp_picks.json` 81.1 %.

## Fix

`tools/genome_ledger_price_integrity.py`:

- Added `price_matches_bar(price, bar, tol=0.01)`: a price is consistent with the market when it is
  within 1 % of the bar close **or** inside the bar's `[low, high]` (1 % tolerance on the range
  edges). Missing range data falls back to the close check only.
- `analyse()` now uses `price_matches_bar` for the verdict (`within_market` list) and reports a new
  `within_bar_range_pct` field alongside the unchanged close-based `within_1pct` and
  `mean_abs_dev_pct`. The printed table gains an `inbar` column.
- The verdict thresholds (`_verdict`) are unchanged: `OK` ≥ 95 %, `MINOR_DEVIATION` ≥ 70 %,
  `STALE_99_BARS` when ≥ 20 % of rows sit 99 bars back, else `PRICES_NOT_MARKET`.
- The module docstring documents the close-or-range rule.

Why this does not weaken detection of genuinely fabricated prices: a price that was stale or taken
from a reversed series lands outside the bar's range. On a 60-row sample of the known-defective
`closed_picks.json`, only 11.7 % of prices fell inside the bar range (vs 0 % within 1 % of the
close), so it is still flagged `STALE_99_BARS` with 35 % of rows at offset 99.

## Tests

`tests/test_genome_price_integrity.py` — 2 new offline tests (10 total, all passing):

- `test_price_matches_bar_accepts_close_or_intra_bar_range` — close, intra-bar spot prices,
  and the 1 % tolerance at both edges.
- `test_price_matches_bar_rejects_prices_outside_the_market` — a price from another bar is
  rejected; missing range data falls back to the close check.

Verification run after the last edit:

- `python -m pytest tests/test_genome_price_integrity.py -q` → `10 passed`.
- `py_compile` on the modified tool → `compile ok`.
- Patched `analyse()` on the live ledgers →
  `mutation_lab_picks.json`: `within_1pct=0.0`, `within_bar_range_pct=100.0`, `verdict=OK`;
  `momentum_scalp_picks.json`: `within_1pct=14.3`, `within_bar_range_pct=100.0`, `verdict=OK`.
- Patched `analyse()` on a 60-row sample of `closed_picks.json` →
  `within_bar_range_pct=11.7`, `pct_at_offset_99=35.0`, `verdict=STALE_99_BARS` (still flagged).

## Note on the ledgers

The generators are left untouched: writing the live spot price at the signal time is the correct
behaviour for a pick ledger. The guard's assumption (price == containing bar's close) was the bug.
