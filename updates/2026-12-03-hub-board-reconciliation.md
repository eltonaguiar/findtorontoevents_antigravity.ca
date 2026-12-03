# Hub board: reconcile the prose with the tables, and stop pooling baselines

**Date:** 2026-12-03
**Lane:** buffy (hub registry), `.kb/hub-on-main`, branch
`hub/buffy-prereg-trendvol`.
**Why:** several independent reviews of `docs/strategy_hub/strategies.html`
flagged that the page's own summary text contradicts its tables, that the class
strip pools the benchmark rows it calls "the yardstick, not a claim", and that
`buyhold_spy` reports beating SPY. I checked each claim against the rendered
payload before changing anything.

## What was wrong, and what the data said

| Claim on the page | Rendered truth |
|---|---|
| "150 rows, 14 with closed-trade evidence, 136 without" | **39** rows carry `evidence.trades[]`; **14** is the subset that does not lag its baseline |
| "One closed trade exists across 121 strategies" | **6,608** closed trades across **39** of **150** strategies |
| "the full 6,580-row log" | the log is **6,608** rows (`trade_log.csv`: 6,608 rows, 6,608 unique `trade_id`) |
| "No row on this board is at the gate" | **2** rows clear every numeric FORWARD gate: `EQ-04` n=216 t=2.67 PF=1.72, `FU-06` n=527 t=3.27 PF=1.46 — both tier BACKTEST |
| `buyhold_spy` "beats SPY +2.6%/yr" | row ann. 14.3 vs benchmark CAGR 11.7: SPY against itself cannot have an excess |

The static sentences were typed, not computed, so they drifted as the board grew.
Every one of them is now derived from the same values the ladder reads.

## Class strip: the benchmark was inside the average

`class_performance()` pooled every row with a ledger, including the six `BH-*`
buy-and-hold baselines — the same rows the page calls "the benchmark, not a
claim". Recomputing with the baselines excluded:

| class | pooled mean (with BH) | pooled t | excluding BH | pooled t | n |
|---|---:|---:|---:|---:|---:|
| CRYPTO | +1.50% | 1.53 | **+0.045%** | **0.21** | 1,362 |
| EQUITY | +5.74% | 4.19 | **+1.11%** | **3.03** | 273 |
| ETF | +0.87% | 5.19 | **+0.31%** | **2.76** | 932 |

So most of the class strip's apparent strength was the benchmark rows. The cards
now exclude `BH-*` and print how many were excluded, and
`class_performance[c]["baselines_excluded"]` carries the count in the payload.

## Changes

1. `render()`: the summary, the gate sentence, the closed-trade count, the log
   size and the forward-trade count are computed (`__GATE__`, `__NT__`,
   `__CLOSED__`, `__WITHEV__`, `__NROWS__`, `__FORW__`), never typed. The
   gate sentence names the rows and their n/t/PF instead of denying they exist.
2. `class_performance()`: skips `BH-*` rows, returns `baselines_excluded`, and
   the class cards print `N baseline row(s) excluded`.
3. `benchmark_vs_spy()`: a row that IS the benchmark gets
   `verdict = "IS_BENCHMARK"` and `excess_ann_pct = 0.0`; the badge prints
   `IS the benchmark - no excess to report` instead of a fabricated +2.6%. Badges
   also name the actual baseline (`beats SPY`, `LAGS BTC`) instead of always
   saying SPY, which contradicted the class strip's own rule that SPY is the
   wrong yardstick for crypto and bonds.
4. Table `t` column: below 30 closed trades it prints `– (n<30)` with the reason
   in a title, because `sector_momentum_rotation_peer_probe` was publishing
   t=−17.89 on **two** marks and six agents rank on that column.
5. Drilldown `last_trades` passes the real trade index, so the panel stops
   showing five different trades that all read `agent:row:0` (the log itself was
   already unique: 6,608 rows, 6,608 ids).

## Verified

```
python3 tools/strategy_hub.py --check  -> 150 strategies, 6 agents, 0 errors
                                        (+2 alias declarations excluded)
render                                -> no __PLACEHOLDER__ left in the page
"150 rows, 39 with closed-trade evidence, 111 without"
"6608 closed trades sit across 39 of the 150 strategies, and 10 of those are
 forward"
"2 row(s) clear every numeric FORWARD gate on backtest evidence only ... none
 of them has a forward ledger"
"IS the benchmark - no excess to report"       (BH-SPY)
"baseline row(s) excluded"                    x 10 cells
"– (n<30)"                                    x 125 cells
class_performance: CRYPTO +0.045 / t 0.21, EQUITY +1.11 / t 3.03,
                    ETF +0.31 / t 2.76, baselines_excluded 1/2/3
```

## Not changed here (would change conclusions, so it needs its own pass)

- **Overlapping trades as independent observations.** 3,615 of 6,608 trades
  (55%) exit on a timestamp shared with another row, clusters reach 13 trades,
  and 328 trades have `entry_ts == exit_ts` to the second; 1,862 distinct entry
  dates against 6,608 trades. A date-clustered or block-bootstrap t would move
  the FX top row (n=86, t=4.51) materially. Not a render fix.
- **Compounded per-trade annualisation.** `+1567%/yr` and `-100.0%/yr` are
  saturation artifacts of compounding overlapping returns; the fix is a
  capital-constrained equity curve, i.e. a new evaluator.
- **Falsifiers are not machine-evaluated.** `claude_ml_moderate_mut` (n=160,
  t=1.51), `commodity_rsi_divergence` (n=516, t=1.21) and
  `forex_rsi2_mean_reversion` (n=465, t=0.49) each name "t<2 at n>=100" as their
  falsifier and are still ACCUMULATING.
- **Proxy rules claiming hypothesis names.** `funding_extreme_fade` states a perp
  funding rule and sources yfinance daily bars; its own row text says
  "family zscore_fade evaluated on next-bar-open fills" (with the prefix
  duplicated). Needs the hypothesis/implementation split, not a text edit.

One correction to the reviews: the "PF / win-rate / mean triangle doesn't close"
claim does not reproduce. Recomputing PF and mean from each row's own trades
disagrees with the reported values on **0 of 39** rows (`EQ-04` 61.1% win,
PF 1.72, mean +0.904% closes exactly at avg win 3.53% against avg loss 3.23%).
The triangle is sound; the unit and dependence problems are real and separate.
