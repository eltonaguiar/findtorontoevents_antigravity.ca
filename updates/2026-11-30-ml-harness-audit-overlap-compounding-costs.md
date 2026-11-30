# ML harness audit: overlapping horizons, pooled compounding, missing costs, under-stated trials

**Date:** 2026-11-30
**Area:** `ml_direction_honest/` (both harnesses)
**Status:** fixed, re-run, verdict unchanged but numbers now defensible

## Why this was done

An external review of the ML results said, correctly, that "zero configurations passed the chosen
thresholds" is not proof of no edge until the harness is checked for: consistent compounding,
realistic trades/costs, overlapping horizons, and repeated testing. All four problems existed here.

## What was broken

1. **Overlapping horizons (4h).** `run.py` accumulated `y_test_h6` at *every* bar. A 6-bar forward
   return scored on consecutive bars shares 5 of its 6 bars with its neighbour, so the effective
   sample was ~6× smaller than reported. Every t-stat and the Deflated Sharpe Ratio were inflated by
   roughly √6 ≈ 2.45×.
2. **Compounding (both).** The 4h harness reported arithmetic means only — no equity, no drawdown.
   The daily harness was worse: `score()` compounded the **pooled cross-symbol** daily return series
   as if 186 instruments were one account, producing a headline total return of
   **+450,728,162%**. Daily direction trades on a pooled frame cannot be compounded that way.
3. **Costs.** The daily scoring code literally said `# ... no costs`, and `--cost-bps 20` in the 4h
   `run.py` was a no-op (`if args.cost_bps != 20`, and 20bp was already the default
   `ROUND_TRIP_FEE`). The cost actually used is `get_total_cost(pair)` =
   `ROUND_TRIP_FEE (20bp) + 2 × SLIPPAGE_MAP[pair]`, i.e. **26 bp for BTCUSDT and 30–40 bp for
   tier-2 pairs** — not the 20 bp the earlier write-up claimed.
4. **Repeated testing.** `aggregate_results` was called with `n_trials=10` while 40 symbol-folds were
   being scored. Worse, DSR happily returned **0.9503 from a 2-trade sample** (DOGEUSDT), which is
   exactly the kind of number that gets quoted out of context.

An outside opinion was obtained through g4f.dev (`nvidia/nemotron-3-ultra-550b-a55b`); it ranked the
overlap problem first and independently estimated the inflation at ~√6, matching the code change.

## What changed

| File | Change |
|---|---|
| `ml_direction_honest/stats.py` | new `nonoverlap_block_stats()`: hit rate, mean net bp, compounded total return, max drawdown, annualized Sharpe and t-stat over **independent** block trades. |
| `ml_direction_honest/evaluate.py` | per-fold net expectancy uses block sampling (step 6 bars); `aggregate_results` computes pooled stats from blocks; DSR is deflated by an honest `n_trials` and is **suppressed (null) below 30 block trades**; `c1..c8` handle a null DSR. |
| `ml_direction_honest/run.py` | block-trade accumulation (step 6); `n_trials = symbols × folds × model targets` (120 here); report records the real per-symbol round-trip cost; MD writer no longer crashes when a symbol has no trades. |
| `ml_direction_honest/walkforward.py` | daily scoring charges 13 bp per unit of position change (26 bp round trip), reports gross vs net bp/day, turnover, and compounds **per symbol** instead of across the pooled panel. |

## Verification

```
/usr/bin/python3 ml_direction_honest/walkforward.py --quick     # exit 0
/usr/bin/python3 ml_direction_honest/run.py                     # exit 0
```

Corrected numbers:

| harness | metric | before | after |
|---|---|---|---|
| daily, logistic | net bp/day | +1.13 (gross, labelled as net) | **−4.73** (t = −13.5, turnover 0.451/day) |
| daily, logistic | per-symbol compounded | +450,728,162% (nonsense) | median **−56.6%**, 2.7% of symbols positive |
| 4h, XRPUSDT | trades scored | ~1,700 overlapping bars | **48 independent blocks**, hit 29.2%, −28.3%, DD −30.4% |
| 4h, all symbols | block trades | — | **99** across 4 years; 6 of 10 symbols traded ≤5 times |
| 4h | DSR | 0.95 from 2 trades | null below 30 blocks; ~0 for XRP/AVAX |

Only always-up / buy-and-hold remains positive on the daily panel (+2.47 bp/day net, 0.002
turnover/day) — that is beta, not an ML edge.

## Conclusion

The negative result survives the audit and is now stated at the right strength: **no directional
edge in these feature sets at these horizons after 26–40 bp round-trip costs**. It does not claim
that no ML strategy can work; the 4h model simply almost never clears the cost hurdle, and where it
does (XRPUSDT, AVAXUSDT) it loses.
