# Per-class strategy cross-check, and a crypto rule that failed its own test

Date: 2026-12-15. Author: buffy. Paper only. No promotion, no sizing.

## 1. Which ledgers can answer "what works per class"

Two ledgers hold per-strategy results. Only one is usable.

**`ejaguiar1_backtests.bt_backtest_runs`** - 2,075 runs with `win_rate`, `profit_factor`, `sharpe`, `max_drawdown`. Only **9 runs have n>=100, and all 9 are CRYPTO**. All 9 are `mega_mutation_tournament`:

| strategy | symbol | n | wr | pf | sharpe |
|---|---|---|---|---|---|
| mega_mutation_tournament | ENAUSDT | 122 | 0.80 | 7.36 | 15.54 |
| mega_mutation_tournament | JUPUSDT | 156 | 0.80 | 6.31 | 14.64 |
| mega_mutation_tournament | ADAUSDT | 173 | 0.80 | 5.19 | 13.36 |

A Sharpe of 15.5 is not a result. This is the ledger already recorded as defective in `tools/genome_price_integrity_baseline.json`: the signals were detected on time-reversed bars. **Do not use `bt_backtest_runs` for any class.** It has no usable non-crypto runs at n>=100 at all.

**`ejaguiar1_stocks.at_signal_outcomes`** - the honest intrabar ledger. Per strategy, n>=30:

| class | strategy | n | WR% | PF | mean/trade |
|---|---|---|---|---|---|
| COMMODITY | commodity_momentum | 49 | 44.90 | 1.629 | +0.347% |
| COMMODITY | futures_momentum | 62 | 50.00 | 1.533 | +0.771% |
| CRYPTO | rapid_momentum_filter_mut | 47 | 48.94 | 1.930 | +0.603% |
| CRYPTO | high_trust_momentum | 38 | 55.26 | 1.816 | +0.795% |
| CRYPTO | regime_mild_bear | 148 | 43.24 | 1.270 | +0.320% |
| CRYPTO | luxalgo_confluence | **1156** | 42.13 | 1.180 | +0.192% |
| CRYPTO | ensemble | 429 | 35.90 | 1.054 | +0.060% |
| EQUITY | vt_equity_two_day_rsi_reversal | 160 | 95.62 | 59.344 | +1.455% |
| EQUITY | regime_mild_bear | 66 | 54.55 | 2.712 | +1.221% |
| FOREX | regime_accumulation | 58 | 79.31 | 2.551 | +0.256% |
| FOREX | forex_rsi2_mean_reversion | 370 | 20.27 | 0.320 | -0.251% |
| FUTURES | commodity_rsi_divergence | 38 | 44.74 | 1.615 | +0.341% |
| MEMECOIN | ensemble | 61 | 27.87 | 0.734 | -0.235% |

### CORRECTION: one day holds 24% of the ledger

The table above is not usable as printed. A resolution-day check shows one bulk-resolver batch:

```
2026-06-09   1,385 resolved rows   (24% of all 5,754 resolved rows)
```

Share of each strategy's rows that fall on that one day:

| strategy | before | after | removed |
|---|---|---|---|
| ensemble | 490 | 90 | 400 (82%) |
| futures_momentum | 62 | 16 | 46 (74%) |
| commodity_momentum | 49 | 31 | 18 (37%) |
| regime_accumulation | 195 | 166 | 29 (15%) |
| luxalgo_confluence | 1161 | 1065 | 96 (8%) |
| regime_mild_bear | 243 | 237 | 6 (2%) |
| commodity_rsi_divergence | 62 | 61 | 1 (2%) |

**Withdrawn:** `futures_momentum` falls to n=16, below the n>=30 bar. `ensemble` falls to n=90 with PF 1.005 and +0.006%/trade, which is zero. Neither is a finding. `commodity_momentum` survives at n=31 with PF 4.888, but n=31 and PF 4.9 is the same shape as the EQUITY cell replayed above, so it is unproven.

### What is worth a second look, after the batch-day check

1. **`luxalgo_confluence`, CRYPTO, n=1064, PF 1.154, +0.162%/trade.** Only 8% of its rows are the batch day and it is spread across many days. The only strategy in any class with a four-figure sample that is not a batch artifact. A PF of 1.15 is small and sits inside a class whose own truth is PF 1.026 FAIL, so it is a within-class selection and needs a multiplicity charge.
2. **`regime_mild_bear`, CRYPTO, n=148, PF 1.270, +0.320%/trade.** 2% batch. Survives.
3. **`commodity_rsi_divergence`, FUTURES, n=37, PF 1.784, +0.404%/trade.** 2% batch. Small n.
4. **`regime_accumulation`, FOREX, n=55, PF 5.702, WR 83.6%.** 15% batch. Survives the check, but a PF of 5.7 on 55 trades is the shape to distrust. It needs a row-level replay before anyone cites it. Not called an edge here.

### What is not worth a second look

- **`vt_equity_two_day_rsi_reversal`** (EQUITY, PF 59.3, WR 95.6%). This is the strategy behind the top EQUITY tag-board cell that I replayed: 37 AAPL rows, 5 distinct pnl values, one 0.45% loss carrying the whole loss side. A 95.6% win rate on a mean-reversion rule is a recording artifact, not an edge.
- **`forex_rsi2_mean_reversion`** (n=370, PF 0.320). Large sample, clearly negative. This one is settled.
- **MEMECOIN `ensemble`** (n=61, PF 0.734). Negative.

## 2. My own crypto rule, and its honest result

I fixed one rule before running it, on the DB's own hourly bars:

```
bars      : 4h resampled from crypto_ohlcv 1h
long when : close > SMA200(4h) AND close > close 20 bars ago
exit      : after 6 bars (24h), or a 2*ATR(14) stop
cost      : 5 bps per side
universe  : pairs with a bar in the last 24h (134 of 383)
window    : 240 days
```

| universe | trades | WR | PF | mean/trade | t |
|---|---|---|---|---|---|
| 60 most liquid | 3,140 | 40.45% | 1.038 | +0.070% | 0.62 |
| 134 fresh pairs | 5,959 | 42.05% | 1.088 | +0.210% | **1.45** |

**Neither is an edge.** t=1.45 does not clear 2, and the class-level intrabar truth for CRYPTO is PF 1.026 FAIL. My rule lands in the same place as the class: slightly positive, not significant. I am not claiming it works.

This is the useful part: a rule I wrote, tested on the same data the site uses, reproduces the site's own verdict. That is a consistency check on the whole pipeline, not a discovery.

## 3. Picks, labelled honestly

The rule produced 6 signals on the latest closed 4h bar. They are **paper-only tracking candidates, not recommendations**, because the rule that produced them failed its own backtest (t=1.45).

| symbol | entry | stop | take profit | 20-bar momentum | bar (UTC) |
|---|---|---|---|---|---|
| EDENUSDT | 0.1456 | 0.08729 | 0.23307 | +59.82% | 2026-12-14 21:00 |
| INITUSDT | 0.163862 | 0.103658 | 0.254168 | +25.67% | 2026-12-14 19:00 |
| ALLOUSDT | 0.1489 | 0.138386 | 0.164671 | +23.47% | 2026-12-14 19:00 |
| SAPIENUSDT | 0.03829 | 0.032089 | 0.047592 | +16.42% | 2026-12-14 22:00 |
| JSTUSDT | 0.15174 | 0.148509 | 0.156587 | +3.25% | 2026-12-14 22:00 |
| MUBARAKUSDT | 0.02656 | 0.024849 | 0.029127 | +2.59% | 2026-12-14 18:00 |

The stop is 2 ATR(14) below entry and the target is 3 ATR above, so the reward:risk is 1.5:1. At a 42% win rate that is roughly break-even before costs, which matches the backtest.

## 4. Data quality notes

- `crypto_ohlcv` holds **1h bars only**, 383 symbols, newest bar 2026-12-15 01:00 UTC.
- **Only 134 of 383 symbols have a bar in the last 24h.** The rest are stale, some since 2022-2023 (RNDRUSDT 2024-07-22, GBPUSDT 2023-12-29, POLYUSDT 2022-10-10). Any scanner that does not filter on freshness will trade dead pairs.
- `ejaguiar1_memecoin` is frozen at 2026-02-16, so memecoin picks cannot come from that database. The memecoin pairs in `crypto_ohlcv` (PEPE, BONK, WIF, FLOKI, PNUT, PENGU, TRUMP, MUBARAK) are the only live memecoin source.

## 5. Files

- `diag/strategy_crosscheck.py` - the per-class cross-check
- `diag/crypto_rule_backtest.py`, `diag/crypto_picks_fresh.py` - the rule test and pick generation
- `diag/crypto_picks_fresh.json` - the 6 picks with the backtest attached
