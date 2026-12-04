# Extensive scan - EQUITY - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by `trading_scan/asset_class_scan.py` (selftest PASSED) driven by the new read-only helper `trading_scan/equity_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL values are **ledger-derived** percentages as recorded in the source files - none was re-resolved intrabar (see Open questions).

Units: every source is converted to **percent** PnL before pooling. `dashboard_data.json`, `competition-stocks.json` (`return_pct`) and `forward_picks.json` (`pnl_pct`) are already percent; `alpha_engine` `pnl_pct`, `multi_asset` `pnl_pct`/`realized_pnl_pct` and `institutional` `pnl_pct` are fractions and were multiplied by 100.

ETF exclusion (protocol: ETFs are a separate class): 9 rows whose `asset_class` said EQUITY/STOCKS but whose symbol is an ETF were dropped and counted - dashboard: `QQQ`, `XLY`, `XLP`, `XLV`, `JETS`; alpha_engine: `XLP`, `XLV`, `XLE`, `XLY`.

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, 782 EQUITY, 5 ETF rows excluded -> **777 kept**; `generated_at` 2026-11-22T04:00:19Z, file mtime 2026-11-22 [SRC: dashboard]
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 rows, 17 equity-ish (EQUITY/STOCKS/CHEAP_STOCKS), 4 ETF rows excluded -> **13 kept** - mtime 2026-11-20 [SRC: alpha_engine]
- [`multi_asset/data/multi_asset_closed.json`](multi_asset/data/multi_asset_closed.json) - 105 rows, 34 EQUITY -> **9 kept** after dedupe (25 re-resolutions of the same (symbol, direction, timestamp, source) entry were removed) - mtime 2026-11-19 [SRC: multi_asset]
- [`multi_asset/data/institutional_closed.json`](multi_asset/data/institutional_closed.json) - 23 rows, 9 EQUITY/PENNY_STOCK -> **8 kept** (1 exact dupe) - mtime 2026-11-19 [SRC: institutional]
- [`STOCKS/competition/competition-stocks.json`](STOCKS/competition/competition-stocks.json) - 12 algorithms x 1,524 SELL exits on 30 S&P-500 tickers, window 2025-05-22 -> 2026-05-22, SPY benchmark +29.34% -> **1,524 kept** (backtest, not forward) - mtime 2026-11-19 [SRC: competition]
- [`STOCKS/competition/forward_picks.json`](STOCKS/competition/forward_picks.json) - 1,621 rows; 976 closed stocks/penny/EQUITY rows with PnL -> **976 kept** (`forward_stocks` 640, `forward_penny_stocks` 329, `forward_equity` 7); resolved 2026-02 -> 2026-05 - mtime 2026-11-19 [SRC: forward]

Sources with **no usable equity closed picks**:

- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, all crypto or forex, zero equity - UNMEASURED
- `ml_battleground/*/data/closed_picks.json` - all crypto symbols - UNMEASURED
- [`paper_trading/data/closed_picks.json`](paper_trading/data/closed_picks.json) - 34 rows, all `*USDT` crypto - UNMEASURED
- [`non_crypto_agent/data/equities_picks.json`](non_crypto_agent/data/equities_picks.json) - `picks: []` (0 picks) - UNMEASURED
- [`STOCKSUNIFY/data/daily-stocks.json`](STOCKSUNIFY/data/daily-stocks.json) + `picks-archive/` - open pick lists with no PnL or status - UNMEASURED
- [`findstocks/portfolio2/data/penny_picks_latest.json`](findstocks/portfolio2/data/penny_picks_latest.json) - open penny picks with TP/SL but no outcome - UNMEASURED
- [`STOCKS/scanners/data/pre_spike_picks.json`](STOCKS/scanners/data/pre_spike_picks.json) - `picks_count: 0`; `top_gainers_picks.json` - 2 open picks - UNMEASURED

Deduplication key: `(symbol, direction, timestamp, source_system)`. Because `competition-stocks.json` and `forward_picks.json` each hold many algorithms in one file, the algorithm is part of `source_system` (`stocks_competition::<algo>`, `stock_forward::<algo>`) - otherwise the key merges genuinely different strategies that traded the same symbol at the same timestamp (277 competition and 505 forward rows would have been collapsed; disclosed, since the protocol key alone would do that). With that identity, 26 rows were removed: 25 multi_asset re-resolutions + 1 institutional exact dupe.

**Pooled population: n = 3,307 closed equity picks with numeric PnL, 66 distinct symbols, 76 distinct strategies.**

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Both seeds are reported: protocol seed `20261203` gives [+0.515, +1.001]; the subtask seed `42` gives [+0.504, +1.011] - the seed changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all EQUITY (pooled) | 3307 | 0.492 | 1.328 | +0.758 | -0.060 | 1.365 | 0.475 | [+0.515, +1.001] | PASS(+expectancy) |
| competition (backtest) | 1524 | 0.561 | 1.825 | +1.625 | +0.710 | 1.421 | 0.536 | [+1.239, +2.040] | PASS(>coinflip,+expectancy) |
| dashboard (live ledger) | 777 | 0.458 | 1.045 | +0.100 | -0.882 | 1.232 | 0.423 | [-0.327, +0.530] | NO_EDGE_EVIDENCE |
| forward_stocks | 640 | 0.433 | 0.924 | -0.209 | -1.675 | 1.211 | 0.395 | [-0.662, +0.282] | NO_EDGE_EVIDENCE |
| forward_penny_stocks | 329 | 0.380 | 1.087 | +0.275 | -3.630 | 1.766 | 0.329 | [-0.551, +1.062] | NO_EDGE_EVIDENCE |
| alpha_engine | 13 | 0.308 | 0.235 | -3.118 | -1.000 | 0.529 | 0.127 | [-8.537, +1.028] | INSUFFICIENT_N |
| multi_asset | 9 | 0.333 | 0.312 | -0.352 | -0.318 | 0.624 | 0.121 | [-0.818, +0.179] | INSUFFICIENT_N |
| institutional | 8 | 0.500 | 0.294 | -3.238 | -0.443 | 0.294 | 0.215 | [-8.284, +1.228] | INSUFFICIENT_N |
| forward_equity | 7 | 0.571 | 4.858 | +9.679 | +2.260 | 3.644 | 0.250 | [-4.144, +31.159] | INSUFFICIENT_N |
| pooled ex competition (backtest) | 1783 | 0.434 | 1.007 | +0.018 | -1.651 | 1.313 | 0.411 | [-0.288, +0.333] | NO_EDGE_EVIDENCE |
| forward only (all 3) | 976 | 0.416 | 1.009 | +0.025 | -3.015 | 1.414 | 0.385 | [-0.418, +0.469] | NO_EDGE_EVIDENCE |
| LONG (all) | 3285 | 0.493 | 1.320 | +0.742 | -0.077 | 1.356 | 0.475 | [+0.513, +0.998] | PASS(+expectancy) |
| SHORT (all) | 15 | 0.400 | 1.261 | +0.158 | -0.040 | 1.681 | 0.198 | [-0.889, +1.546] | INSUFFICIENT_N |
| dashboard score <50 | 724 | 0.452 | 1.034 | +0.074 | -0.907 | 1.252 | 0.416 | [-0.342, +0.477] | NO_EDGE_EVIDENCE |
| dashboard score 50-65 | 51 | 0.529 | 1.089 | +0.260 | +0.555 | 0.968 | 0.395 | [-2.204, +2.444] | NO_EDGE_EVIDENCE |
| dashboard score 65-80 | 2 | 1.000 | INF | +5.513 | +5.513 | UNMEASURED | 0.342 | [+3.526, +7.500] | INSUFFICIENT_N |
| dashboard score >=80 | 0 | - | - | - | - | - | - | - | INSUFFICIENT_N |
| trust >=5 | 305 | 0.525 | 1.471 | +0.945 | +0.389 | 1.333 | 0.469 | [+0.251, +1.651] | PASS(+expectancy) |
| trust >=3 | 554 | 0.489 | 1.189 | +0.387 | -0.299 | 1.242 | 0.448 | [-0.063, +0.861] | NO_EDGE_EVIDENCE |
| trust <3 | 223 | 0.381 | 0.774 | -0.614 | -1.696 | 1.248 | 0.320 | [-1.489, +0.222] | NO_EDGE_EVIDENCE |
| H-E1 cohort score>=50 & trust>=3 | 43 | 0.512 | 1.269 | +0.722 | +0.555 | 1.212 | 0.368 | [-1.605, +2.984] | NO_EDGE_EVIDENCE |
| H-E1 rest | 734 | 0.455 | 1.029 | +0.063 | -0.885 | 1.229 | 0.419 | [-0.353, +0.495] | NO_EDGE_EVIDENCE |
| ex top symbol (AMD) | 3119 | 0.485 | 1.227 | +0.523 | -0.150 | 1.298 | 0.468 | [+0.288, +0.763] | PASS(+expectancy) |
| ex top strategy (Reversal) | 2832 | 0.485 | 1.327 | +0.814 | -0.195 | 1.403 | 0.467 | [+0.521, +1.108] | PASS(+expectancy) |
| ex both | 2670 | 0.478 | 1.224 | +0.556 | -0.355 | 1.333 | 0.459 | [+0.286, +0.832] | PASS(+expectancy) |
| ex top-5 symbols | 2507 | 0.471 | - | +0.202 | - | - | 0.452 | [-0.056, +0.465] | NO_EDGE_EVIDENCE |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03 by `python3 trading_scan/equity_scan.py`.

### Per-symbol (n >= 30)

| symbol | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| AMD | 188 | 0.612 | 2.850 | +4.671 | 0.540 | PASS(>coinflip,+expectancy) |
| XOM | 202 | 0.569 | 1.982 | +1.826 | 0.500 | PASS(>coinflip,+expectancy) |
| CVX | 161 | 0.559 | 1.623 | +1.266 | 0.482 | PASS(+expectancy) |
| AAPL | 147 | 0.592 | 2.417 | +1.413 | 0.511 | PASS(>coinflip,+expectancy) |
| GOOGL | 136 | 0.640 | 3.743 | +3.990 | 0.556 | PASS(>coinflip,+expectancy) |
| AVGO | 84 | 0.690 | 3.194 | +3.960 | 0.585 | PASS(>coinflip,+expectancy) |
| NVDA | 68 | 0.735 | 4.445 | +4.585 | 0.620 | PASS(>coinflip,+expectancy) |
| LIN | 77 | 0.636 | 2.333 | +1.195 | 0.525 | PASS(>coinflip,+expectancy) |
| MRK | 100 | 0.530 | 1.890 | +1.454 | 0.433 | PASS(+expectancy) |
| ABBV | 51 | 0.569 | 2.380 | +1.742 | 0.433 | PASS(+expectancy) |
| KO | 48 | 0.562 | 2.418 | +1.015 | 0.423 | PASS(+expectancy) |
| JPM | 126 | 0.532 | 1.489 | +0.538 | 0.445 | NO_EDGE_EVIDENCE |
| AMZN | 127 | 0.472 | 1.185 | +0.369 | 0.388 | NO_EDGE_EVIDENCE |
| MSFT | 75 | 0.573 | 1.623 | +1.184 | 0.461 | NO_EDGE_EVIDENCE |
| TMO | 53 | 0.528 | 1.538 | +1.055 | 0.397 | NO_EDGE_EVIDENCE |
| UNH | 50 | 0.600 | 1.613 | +1.593 | 0.462 | NO_EDGE_EVIDENCE |
| META | 120 | 0.433 | 0.879 | -0.288 | 0.348 | NO_EDGE_EVIDENCE |
| NFLX | 89 | 0.382 | 0.829 | -0.392 | 0.288 | NO_EDGE_EVIDENCE |
| NIO | 113 | 0.354 | 1.020 | +0.066 | 0.272 | NO_EDGE_EVIDENCE |
| TSLA | 81 | 0.481 | 0.914 | -0.317 | 0.376 | NO_EDGE_EVIDENCE |
| JNJ | 148 | 0.405 | 0.879 | -0.322 | 0.330 | NO_EDGE_EVIDENCE |
| PEP | 41 | 0.561 | 1.765 | +0.968 | 0.410 | NO_EDGE_EVIDENCE |
| MA | 45 | 0.556 | 1.296 | +0.341 | 0.412 | NO_EDGE_EVIDENCE |
| SOFI | 49 | 0.408 | 1.164 | +0.499 | 0.282 | NO_EDGE_EVIDENCE |
| MSTR | 44 | 0.386 | 1.005 | +0.021 | 0.257 | NO_EDGE_EVIDENCE |
| COIN | 45 | 0.311 | 0.644 | -1.489 | 0.195 | NO_EDGE_EVIDENCE |
| COST | 45 | 0.333 | 0.533 | -0.861 | 0.214 | NO_EDGE_EVIDENCE |
| RIOT | 46 | 0.522 | 1.564 | +1.872 | 0.381 | NO_EDGE_EVIDENCE |
| MCD | 47 | 0.404 | 0.383 | -1.342 | 0.276 | NO_EDGE_EVIDENCE |
| PG | 49 | 0.388 | 0.306 | -1.795 | 0.264 | NO_EDGE_EVIDENCE |
| V | 40 | 0.350 | 0.350 | -1.456 | 0.221 | NO_EDGE_EVIDENCE |
| CRM | 71 | 0.394 | 0.494 | -1.663 | 0.289 | NO_EDGE_EVIDENCE |
| ACN | 74 | 0.365 | 0.331 | -2.712 | 0.264 | NO_EDGE_EVIDENCE |
| HD | 68 | 0.235 | 0.184 | -3.274 | 0.150 | NO_EDGE_EVIDENCE |
| ADBE | 78 | 0.256 | 0.252 | -2.883 | 0.173 | NO_EDGE_EVIDENCE |
| MARA | 30 | 0.267 | 0.586 | -1.609 | 0.142 | NO_EDGE_EVIDENCE |

### Per-strategy (n >= 30, 34 strategies qualify) - top 10 / bottom 10 by mean PnL

| strategy | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| Quality | 39 | 0.615 | 2.294 | +4.763 | 0.459 | PASS(+expectancy) |
| PEAD | 67 | 0.507 | 1.984 | +3.653 | 0.391 | PASS(+expectancy) |
| SafeBet | 65 | 0.523 | 1.998 | +3.318 | 0.404 | PASS(+expectancy) |
| GodMode | 117 | 0.615 | 2.397 | +3.141 | 0.525 | PASS(>coinflip,+expectancy) |
| Trend | 91 | 0.593 | 2.230 | +3.092 | 0.491 | PASS(+expectancy) |
| Momentum | 103 | 0.524 | 1.805 | +1.929 | 0.429 | PASS(+expectancy) |
| ML | 141 | 0.624 | 1.876 | +1.823 | 0.542 | PASS(>coinflip,+expectancy) |
| Breakout | 160 | 0.613 | 2.142 | +1.646 | 0.535 | PASS(>coinflip,+expectancy) |
| Value | 44 | 0.545 | 1.298 | +1.352 | 0.401 | NO_EDGE_EVIDENCE |
| Breakout Momentum | 39 | 0.641 | 1.917 | +1.211 | 0.484 | NO_EDGE_EVIDENCE |
| ... | | | | | | |
| BB Revert | 212 | 0.528 | 1.342 | +0.492 | 0.461 | NO_EDGE_EVIDENCE |
| Reversal | 475 | 0.535 | 1.335 | +0.427 | 0.490 | PASS(+expectancy) |
| ML Ranker | 120 | 0.450 | 1.188 | +0.420 | 0.364 | NO_EDGE_EVIDENCE |
| momentum-factor | 76 | 0.447 | 0.894 | -0.244 | 0.341 | NO_EDGE_EVIDENCE |
| stoch-rsi-scout | 45 | 0.467 | 0.647 | -0.725 | 0.329 | NO_EDGE_EVIDENCE |
| rsi-divergence-scout | 37 | 0.351 | 0.483 | -1.570 | 0.218 | NO_EDGE_EVIDENCE |
| Value + Quality | 96 | 0.260 | 0.641 | -1.734 | 0.183 | NO_EDGE_EVIDENCE |
| Quality Compounders | 71 | 0.296 | 0.623 | -1.870 | 0.202 | NO_EDGE_EVIDENCE |
| Dividend Aristocrats | 55 | 0.018 | 0.031 | -5.877 | 0.003 | NO_EDGE_EVIDENCE |

### DSR estimate

Deflated Sharpe over the pooled per-trade PnL series via [`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (Bailey & Lopez de Prado 2014), run read-only:

| population | Sharpe | SR variance | skew | excess kurtosis | n | N trials | DSR |
|---|---|---|---|---|---|---|---|
| pooled | +0.1043 | 0.000268 | +1.224 | +5.535 | 3307 | 76 | 0.99996 |
| competition (backtest) | +0.2036 | 0.000519 | +1.241 | +4.220 | 1524 | 12 | 1.0 |
| pooled ex competition | +0.0028 | 0.000559 | +1.039 | +6.911 | 1783 | 64 | 0.012 |
| forward only | +0.0036 | 0.001019 | +1.472 | +8.579 | 976 | 13 | 0.056 |
| dashboard | +0.0169 | 0.001279 | +0.358 | +2.018 | 777 | 45 | 0.039 |

The pooled DSR of ~1 is produced by the backtest population alone. Every non-backtest population has a DSR between 0.01 and 0.06, i.e. the observed Sharpe is indistinguishable from what 45-64 trials of noise would produce.

### Hypothesis verdicts

| hypothesis | cohort | comparison | verdict | why |
|---|---|---|---|---|
| H-E1: score>=50 AND trust>=3 beats the rest (the 2.62 filtered PF claim) | n=43, WR 0.512, avg +0.722, PF 1.269, wilson_lo 0.368 | n=734, WR 0.455, avg +0.063, PF 1.029 | **PASS (directional), 2.62 NOT reproduced** | cohort WR and mean are both higher, but the cohort clears no gate (n=43 >= 30 yet wilson_lo 0.368 and boot CI [-1.605, +2.984] straddles 0) and its PF is 1.269, not 2.62. The prior claim came from n=119; this dashboard snapshot holds only 43 such picks. |
| H-E2: net-negative despite high WR (avg win < abs avg loss while WR > 50%) | pooled WR 0.492, avg win +6.242, avg loss -4.573, payoff 1.365 | - | **FAIL** | WR is 49.2%, not above 50%, and payoff is 1.365 > 1: winners are larger than losers. The "high WR, bad payoff" characterisation does not hold on this pool - the opposite asymmetry (low-ish WR, good payoff) does. |
| H-E3: one symbol or strategy drives the class result | AMD removed: n=3119, avg +0.523; Reversal removed: n=2832, avg +0.814; both: n=2670, avg +0.556 | pooled avg +0.758 | **PASS** | the sign and the magnitude class survive both removals, and each slice still passes +expectancy. But the top-5 symbols hold 30.9% of total abs PnL and the top 1% of picks hold 41.8% of net PnL - concentrated in the tail, not in one name. |

### Concentration

- Top symbol by abs PnL: `AMD` (10.3% share), top-5 (`AMD`, `XOM`, `GOOGL`, `CVX`, `NIO`) 30.9%.
- Within the backtest: top-5 (`AMD`, `GOOGL`, `TSLA`, `AVGO`, `NVDA`) 37.1%.
- The mean is tail-driven: median PnL is -0.060 while the mean is +0.758; the top 1% of picks (33 rows) carry 41.8% of net PnL.
- The real concentration is by **source type**, not symbol or strategy: removing the S&P-500 backtest drops the class from avg +0.758 (PASS(+expectancy)) to +0.018 with boot CI [-0.288, +0.333] (NO_EDGE_EVIDENCE).

## Passing sub-populations

- competition backtest (S&P-500, 12 algorithms) - n=1524 - WR 0.561 - wilson_lo 0.536 - gate=PASS(>coinflip,+expectancy) - [SRC: competition]. **Backtest, not forward**; SPY returned +29.34% over the same window, so part of this is beta in a rising market.
- `NVDA` - n=68 - WR 0.735 - wilson_lo 0.620 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled, mostly competition+forward]
- `AVGO` - n=84 - WR 0.690 - wilson_lo 0.585 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `GOOGL` - n=136 - WR 0.640 - wilson_lo 0.556 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `LIN` - n=77 - WR 0.636 - wilson_lo 0.525 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `AMD` - n=188 - WR 0.612 - wilson_lo 0.540 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `AAPL` - n=147 - WR 0.592 - wilson_lo 0.511 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `XOM` - n=202 - WR 0.569 - wilson_lo 0.500 (0.5004 - a hair above the boundary) - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `ML` - n=141 - WR 0.624 - wilson_lo 0.542 - gate=PASS(>coinflip,+expectancy) - [SRC: competition]
- `Breakout` - n=160 - WR 0.613 - wilson_lo 0.535 - gate=PASS(>coinflip,+expectancy) - [SRC: competition]
- `GodMode` - n=117 - WR 0.615 - wilson_lo 0.525 - gate=PASS(>coinflip,+expectancy) - [SRC: competition]
- `Reversal` - n=475 - WR 0.535 - wilson_lo 0.490 - gate=PASS(+expectancy) (coin flip not cleared) - [SRC: competition]
- `CVX` n=161, `MRK` n=100, `Quality` n=39, `PEAD` n=67, `SafeBet` n=65, `Trend` n=91, `Momentum` n=103, `ABBV` n=51, `KO` n=48 - gate=PASS(+expectancy) only (wilson_lo < 0.50) - [SRC: pooled/competition]
- trust>=5 (dashboard) - n=305 - WR 0.525 - wilson_lo 0.469 - gate=PASS(+expectancy) - [SRC: dashboard]

Multiple comparisons: 3 hypotheses + 36 symbols + 34 strategies + 6 score/trust slices were inspected, so every PASS above is **exploratory** and none is promoted on this evidence alone. At 60-odd slices, several PASS(+expectancy) results are expected by chance.

## Weak/falsified populations

- all EQUITY pooled - n=3307 - WR 0.492 - only PASS(+expectancy); the coin-flip gate fails and the median pick loses money [SRC: pooled]
- dashboard (live ledger) - n=777 - WR 0.458 - NO_EDGE_EVIDENCE, boot CI straddles 0 [SRC: dashboard]
- forward_stocks - n=640 - WR 0.433 - avg -0.209, boot CI [-0.662, +0.282]: the forward book is negative-mean [SRC: forward]
- forward_penny_stocks - n=329 - WR 0.380 - avg +0.275 but median -3.630, NO_EDGE_EVIDENCE [SRC: forward]
- pooled ex competition - n=1783 - avg +0.018 - NO_EDGE_EVIDENCE, DSR 0.012 [SRC: pooled]
- `Dividend Aristocrats` - n=55 - WR 0.018 - avg -5.877, the worst statistically significant strategy [SRC: forward_stocks]
- `Quality Compounders` - n=71 - WR 0.296 - avg -1.870 [SRC: forward_stocks 46 + forward_penny_stocks 25]
- `Value + Quality` - n=96 - WR 0.260 - avg -1.734, boot CI [-3.215, -0.069] entirely below 0 [SRC: forward_stocks 67 + forward_penny_stocks 29]
- `HD` - n=68 - WR 0.235 - avg -3.274; `ADBE` - n=78 - WR 0.256 - avg -2.883; `ACN` - n=74 - WR 0.365 - avg -2.712 - the largest reliable losers [SRC: competition/forward]
- `JNJ` - n=148 - WR 0.405 - avg -0.322 and `META` - n=120 - WR 0.433 - avg -0.288 - the only two symbols with n>=100 and a negative mean [SRC: pooled]
- alpha_engine equity - n=13 - WR 0.308 - every symbol-level number here is INSUFFICIENT_N [SRC: alpha_engine]
- Prior claim "equity: high WR but negative payoff asymmetry" - **falsified**: WR 0.492 (< 50%) and payoff 1.365 (> 1) [SRC: pooled]
- Prior claim "score>=50 + trust>=3 -> PF 2.62" - **not reproduced**: PF 1.269 on n=43 [SRC: dashboard]

## Suggested variations with pre-registered tests

One variant per passing or near-passing sub-population. None was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| V1 S&P-500 multi-algo book, forward paper (the only class-level PASS) | the backtest edge survives out-of-sample and is not SPY beta | run the same 12 algorithms forward for 90 days, resolve intrabar-true, compare against SPY on the same window | n>=100 closed, wilson_lo>0.50, boot_lo>0, and mean PnL > SPY return over the window, after 2x costs |
| V2 high-liquidity momentum basket (`NVDA`, `AVGO`, `GOOGL`, `AMD`, `AAPL`, `LIN`) | the per-symbol PASSes are one shared large-cap momentum factor, not 6 independent edges | pool the 6 names into one series, forward paper 90 days | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs; also test the basket vs the equal-weight S&P proxy |
| V3 dashboard trust>=5 (near-passing: PASS(+expectancy), wilson_lo 0.469) | trust tier predicts real outcomes | 90 days of new dashboard closed picks with trust>=5 | n>=100, wilson_lo>0.50, boot_lo>0 |
| V4 H-E1 cohort score>=50 & trust>=3 | the 2.62 claim exists at larger n | collect n>=100 new such picks from the dashboard | n>=100, wilson_lo>0.50, boot_lo>0, PF>2.62 to confirm the original claim |
| V5 inverse of `Dividend Aristocrats` | the loss is systematic (chasing defensives into fixed TP/SL), so the inverse is the edge | short/flip the same signals forward paper | n>=30, wilson_lo>0.50, boot_lo>0 - on the *inverse* series |
| V6 Bollinger MR on liquid large caps (pre-registered as requested) | mean reversion on liquid large caps beats the current breakout-heavy mix | Bollinger(20,2) entry on `AAPL/MSFT/GOOGL/AMZN/NVDA/JPM` with a time exit, forward paper 90 days | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |

Acceptance for every variant uses the protocol gates G1-G4 plus costs x2 and intrabar-true resolution, and a 90-day forward paper window before any promotion. V6 is exploratory: the existing `Bollinger MR` population is n=73, WR 0.507, avg +0.713, NO_EDGE_EVIDENCE.

## Open questions

- **Intrabar-true vs ledger:** every number here is ledger-derived. The sources carry entry, TP, SL and exit prices, so TP-vs-SL-inside-one-bar ambiguity cannot be settled without OHLC bars. `data/equity_quote_cache/` holds quote snapshots, not full bar history, so re-resolution was out of scope for this subtask. Until it is done, every WR is a ledger WR.
- **Backtest vs forward:** the only class-level PASS is a 12-month backtest over a rising market (SPY +29.34%). The forward book on the same file is flat (n=976, avg +0.025, DSR 0.056). A beta-adjusted comparison (mean PnL vs SPY over the same window) is UNMEASURED here because the per-trade entry dates were not aligned to benchmark returns.
- **Win-rate definition mismatch:** `competition-stocks.json` reports `win_rate_pct` 23-30% per algorithm, but that is wins/all trades including buys (e.g. GodMode 72 wins / 243 trades = 29.6%). Per-exit WR is wins/(wins+losses) = 61.5% for GodMode, which matches the 0.615 this scan computes from SELL rows. Both are reported; neither is wrong, they measure different denominators.
- **alpha_engine units:** its `pnl_pct` is a fraction, not a percent. A direction-aware check against entry/exit prices matched every equity row (e.g. `AAPL` SHORT -0.000397 -> -0.0397%), so the x100 conversion in the adapter is correct - but any consumer that reads the field as percent would understate this source 100x.
- **multi_asset duplicates:** 25 rows are re-resolutions of the same entry at different `closed_at` timestamps with different PnL. Only the first is kept; if the latest resolution is the truth instead, those 25 rows change (multi_asset n would stay 9 either way, with different values).
- **Score and trust scales:** only dashboard rows carry a 0-100 `score` and `trust_score`. Competition rows carry `score` on a 0-1 scale, forward rows 0.30-1.00, and forward `EQUITY` rows 60-80 - these were deliberately **not** folded into the score buckets, so H-E1 is a dashboard-only statement.
- **Costs:** the ledger PnL is gross. Protocol demands costs x2 before promotion; none of the PASS slices has been re-scored net of commissions/slippage.
- **Short side:** only 15 SHORT picks exist across all sources, so the equity scan says nothing about shorting - INSUFFICIENT_N by construction.
- **DSR plausibility:** the pooled DSR ~1 is driven by the backtest series; on every forward/live slice DSR is 0.01-0.06. A per-strategy DSR would need >=30-return per-strategy series, which only the competition algorithms have.

## Least survivable number

**The pooled mean +0.758% (PF 1.328, PASS(+expectancy)).** It is the only class-level positive number, and it is produced almost entirely by the 1,524-row S&P-500 backtest: removing that source leaves n=1783, avg +0.018, boot CI [-0.288, +0.333], DSR 0.012. The pooled median is already negative (-0.060), 41.8% of net PnL sits in the top 1% of picks, and the forward book from the same project is flat (avg +0.025). Treat the equity class as **no edge demonstrated** until V1 is run forward, intrabar-true, net of 2x costs, and beats SPY on the same window.
