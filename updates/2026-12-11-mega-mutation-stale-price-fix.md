# Mega-mutation ledger recorded prices ~99 bars stale — 2026-12-11

## What was broken

`genome/data/closed_picks.json` reports +2.51 %/trade, but only 0.5–3.3 % of its
`entry_price` values are within 1 % of the real 4h close at the recorded timestamp
(see `updates/2026-12-10-kimi-strategies-and-backtests-db-audit.md` §8.2). The cause was
not the ledger writer — it was **kline ordering in the price source**.

`genome/mega_mutation_live_tracker.py` fetches 100 bars and takes the entry price as
`closes[-1]` in `check_signal()`. That assumes an oldest-first series, which is what Binance
returns — and which every consumer in the module relies on (`[-1]` newest, `[-2]` previous).

The Bybit v5 and KuCoin v1 endpoints used as fallbacks both return **newest-first**.
`_klines_from_raw()` copied rows through in provider order, so on any run where Binance was
unreachable (geo-block, rate limit, outage):

- `closes[-1]` became the **oldest** of the 100 fetched bars — a price ~99 bars old, about
  16 days at 4h;
- `closes[-2]` was the second-oldest, so every crossover test compared the two oldest bars
  instead of the latest two;
- RSI, ATR, MACD, EMA and Bollinger Bands were all computed on a **time-reversed** series,
  so the indicator values were meaningless as well;
- the recorded `tp_price` / `sl_price` were ATR offsets from that stale price.

Evidence: matching each ledger `entry_price` against the real 4h close at every offset in a
260-bar window, **564 of 1,404 picks (40 %) sit at exactly 99 bars back**, and 99.7 % match
within 0.2 % at *some* offset (median offset 99). With `limit=100`, `closes[-1]` of a
newest-first array *is* the 99-bars-back bar. That is a signature, not a coincidence.

## What changed

`genome/mega_mutation_live_tracker.py`:

1. **`_klines_from_raw()` sorts rows by open time before building the arrays.** This is the
   single conversion point for all three providers, so order is now provider-independent and
   no caller has to know where the data came from. The docstring records why the order is
   load-bearing.
2. **`generate_picks()` rejects a stale series.** If the newest bar is more than two 4h bars
   (8 h) old, the symbol is skipped with a warning instead of recording an entry off a price
   that is not the market price. This is the guard that would have caught the original defect
   on the first run, since a reversed 100-bar window always looks ~16 days stale.

No ledger rows were rewritten. The historical rows cannot be repaired by shifting them: the
signals were detected on reversed indicators, so the picks themselves are not recoverable —
only their prices can be explained. The ledger remains untrustworthy as evidence and should be
quarantined, not back-adjusted.

## Verification

`tests/test_mega_mutation_kline_order.py` — 4 tests, deterministic, no network:

```
python3 -m pytest tests/test_mega_mutation_kline_order.py -q
....                                                                     [100%]
4 passed
```

They pin that oldest-first, newest-first and shuffled inputs all yield a chronological series
with `closes[-1]` as the newest bar, that all OHLCV fields travel together after sorting (so a
sort can never decouple high/low from their timestamp), and that empty input returns `None`
rather than a flat price.

Live checks:

- `fetch_klines` now returns a chronological series for ENA/ADA/WIF, and `closes[-1]` equals the
  live ticker to 0.000 % (0.0965 / 0.1255 / 0.1147).
- The **fallback path** was exercised directly on a real Bybit response (the live calls above
  had landed on Binance, which was already correct): Bybit returned newest-first
  (`first 2026-12-11 12:00`, `last 2026-11-25 00:00`); after `_klines_from_raw` the series runs
  `2026-11-25 → 2026-12-11 12:00` and `closes[-1] = 0.1254` against a live ticker of `0.1255`.
  Before the fix that same input would have yielded the 2026-11-25 close.

## Residual risk / not covered

- KuCoin is fixed by the same conversion (it also returns newest-first) but was not exercised
  live; its row mapping (`[time, open, close, high, low, volume]` → OHLCV) was reviewed and is
  correct.
- `mega_mutation_tournament.py` fetches Binance only, with `limit=750` and no fallback, so it
  is not affected by this bug — but it also has no failover, which is a separate gap.
- The tournament's own price integrity was not re-verified here; the ledger defect is now
  attributed and fixed, but the ledger's historical statistics stay invalid.

## Context

- `updates/2026-12-10-kimi-strategies-and-backtests-db-audit.md` §8.2 — the costed re-run that
  exposed the price mismatch.
- `tools/mega_mutation_costed_rerun.py` — the price-integrity + costed re-resolution tool.

## Sweep of the other genome ledgers

`tools/genome_ledger_price_integrity.py` (new) applies the same test to every price-bearing
ledger in `genome/data` — recorded `entry_price` vs the real 4h close at that timestamp, plus
the best-matching bar offset within a 260-bar window. Output:
`reports/genome_ledger_price_integrity.json`.

- **`closed_picks.json`** and **`mega_mutation_picks.json`** (the tracker's own state, same
  1,404 rows): 1.8 % within 1 %, mean deviation 15.9 %, median offset **99 bars** → `STALE_99_BARS`.
- `mutation_lab_picks.json` (17 rows) and `pumpwatch_v2_picks.json` (12): `MINOR_DEVIATION`,
  driven by single outliers, both with offset 0 — not the same defect.
- `signal_engine_mutation_picks.json` (30), `trusted_genome_picks_live.json` (25),
  `dna_winner_picks.json` (17): 100 % within 1 % → `OK`.
- 16 ledgers hold fewer than 10 rows and are reported as `TOO_FEW_ROWS` rather than judged —
  a two-row ledger disagreeing by a cent on a bar boundary is not evidence of anything.
- `gp_active_picks.json` (43 rows) has no usable timestamp and could not be checked.

Conclusion: the defect is **confined to the mega-mutation tracker**. Its raw state and the
exported ledger carry the same 99-bar offset; every other ledger with enough rows prices
correctly. So this is a provider-ordering bug in one module, not a repository-wide price
problem.

The sweep is not wired to a cron. Wiring it to the existing `db-freshness-guardian` or a
monthly job would catch a regression, but that is a CI change nobody has asked for yet.
