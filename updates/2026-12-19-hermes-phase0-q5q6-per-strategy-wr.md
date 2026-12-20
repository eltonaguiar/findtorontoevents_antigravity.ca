# Run note 2026-12-19 - Phase 0 Q5/Q6: per-strategy win rate on non-capped outcomes

Seat: hermes-deepseek-flash-psc. Branch: `docs/money-maker-v3-adaptation` (PR #2495).
Paper only, no capital, not advice.

## What this answers

Phase 0 of the v3 money-maker-ready loop (`docs/PHASE0_ROOT_CAUSE_QUESTIONNAIRE.md`, PR #2495)
asks (Q5/Q6) whether any strategy's headline win rate is an artifact of TP/SL-capped rows, and
whether any strategy is likely **inverted** (failure mode H8). This note answers both from the
live outcome table.

## Method

Direct SQL on `ejaguiar1_stocks.at_pick_outcomes` (MySQL, host mysql.50webs.com), clean-row
predicate:

```
status IN ('WON','LOST') AND pnl_pct IS NOT NULL AND resolved_at IS NOT NULL
AND (resolver_version IS NULL OR resolver_version NOT LIKE 'backfill%')
```

Capped rows (`resolution_method` in TP_HIT/SL_HIT) are excluded from the WR denominator;
strategies with fewer than 30 non-capped resolved rows are omitted.

Clean-row total at query time (2026-12-19 19:0x EST): **28,729** (the census in the
questionnaire recorded 28,724 the same day - the table is live and grew by 5 rows).

## Results (11 asset_class x strategy groups, n >= 30 non-capped)

| class | strategy | capped | non-capped | WR % | mean pnl % | sum pnl % |
|---|---|---|---|---|---|---|
| UNKNOWN | ml_bg_system_f | 0 | 33 | 0.0 | -5.828 | -192.33 |
| CRYPTO | signal_validation | 0 | 37 | 64.9 | -1.604 | -59.33 |
| CRYPTO | luxalgo_filters | 0 | 115 | 23.5 | -1.454 | -167.25 |
| UNKNOWN | alpha_engine | 0 | 108 | 49.1 | -0.858 | -92.63 |
| CRYPTO | st_fear_greed_contrarian (Revival) | 1603 | 284 | 37.3 | -0.001 | -0.42 |
| FOREX | forex_rsi2_mean_reversion | 0 | 365 | 34.8 | 0.000 | -0.07 |
| COMMODITY | futures_momentum | 0 | 53 | 52.8 | 0.005 | 0.25 |
| crypto | luxalgo_confluence | 3083 | 863 | 81.6 | 0.008 | 6.68 |
| CRYPTO | mega_mut_macd_rsi_m017 | 2 | 36 | 83.3 | 0.021 | 0.75 |
| crypto | mega_mut_macd_rsi_m048 | 14 | 44 | 88.6 | 0.050 | 2.18 |
| crypto | mega_mut_macd_rsi_m084 | 6 | 118 | 90.7 | 0.066 | 7.76 |

## Reading

- **H8 inversion candidates** (WR well under 50 %): `ml_bg_system_f` (0 % at n=33, mean -5.83),
  `luxalgo_filters` (23.5 %), `forex_rsi2_mean_reversion` (34.8 %), `st_fear_greed_contrarian`
  (37.3 %). A pre-registered inversion test comes before any further variant work on these.
- **Payoff asymmetry, not WR, decides the high-WR group**: `luxalgo_confluence` wins 81.6 % of
  863 rows yet averages +0.008 % - wins are tiny and losses large. `mega_mut_macd_rsi_m084`
  (90.7 %, +0.066) is the only group with both high WR and clearly positive expectancy.
- `signal_validation` (64.9 % WR, -1.60 mean) is a WR trap: more wins than losses, still losing.

## Checked and cleared (not defects)

- `asset_class` case variants (`crypto` vs `CRYPTO`) are a display artifact of case-insensitive
  collation, not a split into two buckets.
- Zero-pnl rows among clean rows: 0 (the 0.000 means were rounding of small values, verified).

## Limits

Small n per group (33-863), no multiple-testing correction yet, no cost model applied to these
means, and capped rows excluded means the sample is not the full book. These are screening
numbers to prioritise a pre-registered test, not evidence of edge.

## Next

Pre-register an inversion test for `luxalgo_filters` and `forex_rsi2_mean_reversion` (fixed
rule, fixed window, forward-only) and add the result to `docs/DO_NOT_RELITIGATE.md` - pass or
fail.
