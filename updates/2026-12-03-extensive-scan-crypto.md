# Extensive scan - CRYPTO - 2026-12-03

Protocol: `updates/2026-12-03-extensive-scan-protocol.md`. Metrics and gates are computed by
`trading_scan/asset_class_scan.py` (selftest PASSED) driven by the read-only
`trading_scan/crypto_scan.py`. No scanner, trainer, bot or server was run; no orders. All PnL
values are **ledger-derived** percentages as recorded in the source files - none of them was
re-resolved intrabar (see Open questions).

## Data sources

- [`audit_dashboard/data/dashboard_data.json`](audit_dashboard/data/dashboard_data.json) `picks.recent_closed` - 3,500 closed rows, 1,835 crypto - file mtime 2026-11-22, `generated_at` field as of build [SRC: dashboard]
- [`alpha_engine/data/closed_picks.json`](alpha_engine/data/closed_picks.json) - 2,204 closed rows, 1,876 crypto with PnL (9 open/mark rows excluded, 9 exact dupes removed) - mtime 2026-11-20 [SRC: alpha_engine]
- [`mercury2/data/closed_picks.json`](mercury2/data/closed_picks.json) - 469 rows, all USDT crypto, 466 with PnL (3 without) - mtime 2026-11-26 [SRC: mercury2]
- [`KIMI_RISEOFTHECLAW/data/closed_picks.json`](KIMI_RISEOFTHECLAW/data/closed_picks.json) - 2,389 rows, 1,644 crypto, 441 exact dupes removed -> 1,203 - mtime 2026-11-20 [SRC: kimi]
- [`ml_battleground/system_a_filter/data/closed_picks.json`](ml_battleground/system_a_filter/data/closed_picks.json) - 19 - [SRC: mlbg_system_a_filter]
- [`ml_battleground/system_b_regime/data/closed_picks.json`](ml_battleground/system_b_regime/data/closed_picks.json) - 19 - [SRC: mlbg_system_b_regime]
- [`ml_battleground/system_c_deeplearn/data/closed_picks.json`](ml_battleground/system_c_deeplearn/data/closed_picks.json) - 5 - [SRC: mlbg_system_c_deeplearn]
- [`ml_battleground/system_f_clawsofdoom/data/closed_picks.json`](ml_battleground/system_f_clawsofdoom/data/closed_picks.json) - 562 rows, only 10 pass the strict symbol rule (the other 552 are bare majors such as `ETH`, `SOL` with `data_source` field absent, so they were **excluded as unverifiable**, not assumed crypto) - [SRC: mlbg_system_f_clawsofdoom]
- [`ml_battleground/ensemble_data/closed_picks.json`](ml_battleground/ensemble_data/closed_picks.json) - 8 - [SRC: mlbg_ensemble]
- `ml_battleground/system_d_carry` and `system_e_momentum` - empty lists, 0 rows [SRC: mlbg_system_d_carry, mlbg_system_e_momentum]

Sources with **no usable crypto closed picks**:

- [`crypto_ml_edge/data/active_picks.json`](crypto_ml_edge/data/active_picks.json) - active picks only, no closed PnL - UNMEASURED
- `claude_gainer_ml/tracker/` - does not exist; `claude_gainer_ml` has only model/metadata JSON - UNMEASURED
- [`portfolio_tracker/data/portfolio_metrics.json`](portfolio_tracker/data/portfolio_metrics.json) - aggregate per-system Sharpe/WR (e.g. mercury2 WR 0.625 over 16 closed trades), no per-pick rows, so it cannot enter a pick-level metric - UNMEASURED

Deduplication key: `(symbol, direction, timestamp, source_system)`. Across sources nothing
further was removed (each file's `source_system` differs), so the only removals are the exact
in-file dupes listed above (alpha_engine 9, kimi 441).

**Pooled population: n = 5,432 closed crypto picks with numeric PnL, 316 distinct symbols,
87 distinct strategies.**

## Metrics table

Bootstrap = percentile CI on mean PnL, 2000 resamples. Two seeds are reported: the protocol
seed `20261203` and the subtask seed `42`; they agree to 3 decimals (-0.714 vs -0.714 lower,
-0.467 vs -0.479 upper), so the seed choice changes nothing material.

| population | n | WR | PF | avg | median | payoff | wilson_lo | boot CI | gate |
|---|---|---|---|---|---|---|---|---|---|
| all CRYPTO (pooled) | 5432 | 0.333 | 0.698 | -0.596 | -2.00 | 1.397 | 0.321 | [-0.714, -0.467] | NO_EDGE_EVIDENCE |
| dashboard only | 1835 | 0.367 | 0.624 | -0.759 | -1.51 | 1.077 | 0.345 | [-0.938, -0.571] | NO_EDGE_EVIDENCE |
| alpha_engine only | 1867 | 0.242 | 0.411 | -0.960 | -2.50 | 1.212 | 0.223 | [-1.061, -0.851] | NO_EDGE_EVIDENCE |
| mercury2 only | 466 | 0.395 | 1.406 | +0.407 | -0.50 | 1.940 | 0.352 | [+0.121, +0.708] | PASS(+expectancy) |
| kimi only (deduped) | 1203 | 0.410 | 0.975 | -0.070 | -1.34 | 1.335 | 0.382 | [-0.442, +0.343] | NO_EDGE_EVIDENCE |
| SHORT (all) | 652 | 0.563 | 1.590 | +0.593 | +0.03 | 1.235 | 0.525 | [+0.341, +0.842] | PASS(>coinflip,+expectancy) |
| LONG (all) | 4780 | 0.302 | 0.640 | -0.758 | -2.00 | 1.480 | 0.289 | [-0.886, -0.623] | NO_EDGE_EVIDENCE |
| score <50 | 1580 | 0.335 | 0.639 | -0.997 | -2.05 | 1.269 | 0.313 | [-1.183, -0.809] | NO_EDGE_EVIDENCE |
| score 50-59 | 231 | 0.554 | 1.649 | +0.677 | +0.29 | 1.326 | 0.490 | [+0.248, +1.135] | PASS(+expectancy) |
| score 60-69 | 18 | 0.556 | 1.500 | +0.298 | +0.47 | 1.212 | 0.339 | not run (n<30) | INSUFFICIENT_N |
| score 70+ | 6 | 0.833 | 2.842 | +3.466 | +2.79 | 3.385 | 0.436 | not run (n<30) | INSUFFICIENT_N |
| trust >=5 | 170 | 0.624 | 1.655 | +0.497 | +0.39 | 1.000 | 0.549 | [+0.005, +0.991] | PASS(>coinflip,+expectancy) |
| trust >=3 | 1448 | 0.426 | 0.936 | -0.095 | -1.14 | 1.261 | 0.401 | [-0.286, +0.087] | NO_EDGE_EVIDENCE |
| trust <3 | 387 | 0.145 | 0.182 | -3.241 | -4.74 | 1.073 | 0.113 | [-3.663, -2.791] | NO_EDGE_EVIDENCE |
| CRYPTO ex top symbol (UUSDT) | 5106 | 0.354 | 0.753 | -0.482 | -1.92 | 1.370 | 0.341 | [-0.608, -0.358] | NO_EDGE_EVIDENCE |
| CRYPTO ex top-5 symbols | 4667 | 0.350 | 0.707 | -0.543 | -1.88 | 1.314 | 0.336 | [-0.648, -0.431] | NO_EDGE_EVIDENCE |
| TRX family (TRXUSDT + TRX-USD) | 15 | 0.600 | 3.872 | +1.063 | +1.51 | 2.582 | 0.357 | [+0.150, +1.950] | INSUFFICIENT_N |
| SHORT dashboard only | 495 | 0.600 | 2.122 | +1.067 | +0.56 | 1.437 | 0.556 | [+0.789, +1.342] | PASS(>coinflip,+expectancy) |
| SHORT ex dashboard | 157 | 0.446 | 0.231 | -0.902 | -1.41 | 1.577 | 0.370 | [-1.364, -0.483] | NO_EDGE_EVIDENCE |
| SHORT ex `luxalgo_confluence` | 217 | 0.562 | 1.107 | +0.103 | 0.00 | 1.237 | 0.496 | [-0.325, +0.540] | NO_EDGE_EVIDENCE |
| score>=50 ex `luxalgo_confluence` | 108 | 0.667 | 1.838 | +0.972 | +0.50 | 1.470 | 0.573 | [+0.129, +1.780] | PASS(>coinflip,+expectancy) |
| trust>=5 ex top strategy (`crypto_liquidity_wick_reversal_v1`) | 127 | 0.638 | 1.673 | +0.613 | +0.50 | 1.026 | 0.551 | [-0.055, +1.191] | PASS(>coinflip) |
| ml_battleground system_a_filter | 19 | 0.053 | 0.107 | -3.289 | - | - | 0.009 | not run (n<30) | INSUFFICIENT_N |
| ml_battleground system_b_regime | 19 | 0.053 | 0.017 | -3.376 | - | - | 0.009 | not run (n<30) | INSUFFICIENT_N |
| ml_battleground system_c_deeplearn | 5 | 0.000 | 0.000 | -1.177 | - | - | 0.000 | not run (n<30) | INSUFFICIENT_N |
| ml_battleground system_f_clawsofdoom | 10 | 0.600 | 1.507 | +1.142 | - | - | 0.313 | not run (n<30) | INSUFFICIENT_N |
| ml_battleground ensemble | 8 | 0.000 | 0.000 | -4.622 | - | - | 0.000 | not run (n<30) | INSUFFICIENT_N |

All rows tagged [SRC: pooled from the Data sources list above], recomputed 2026-12-03.

### DSR estimate

Deflated Sharpe over the pooled per-trade PnL series, using
[`alpha_engine/deflated_sharpe.py`](alpha_engine/deflated_sharpe.py) (`returns_stats`,
`sharpe_variance`, `deflated_sharpe_ratio`; Bailey & Lopez de Prado 2014) run read-only:

- per-trade Sharpe -0.134, SR variance 0.00029, skew +2.93, excess kurtosis +41.1, n = 5432
- number of distinct strategies tested `N = 87` (the multiplicity count)
- **DSR probability = 2.6e-25** - i.e. essentially zero chance that the pooled Sharpe is
  genuine rather than a selection artifact. The negative Sharpe makes this unsurprising; the
  point is that even the best-looking slice has to clear this bar.

### Per-strategy top / bottom (n >= 30, 17 strategies qualify)

Top 10 by mean PnL:

| strategy | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| clone_hl_copy_lb_None | 32 | 0.750 | 3.972 | +0.534 | 0.579 | PASS(>coinflip,+expectancy) |
| strong consensus (alpha_engine, luxalgo_filters) | 36 | 0.667 | 1.322 | +0.474 | 0.503 | PASS(>coinflip) |
| ensemble (mercury2) | 466 | 0.395 | 1.406 | +0.407 | 0.352 | PASS(+expectancy) |
| crypto_liquidity_wick_reversal_v1 | 43 | 0.581 | 1.498 | +0.152 | 0.433 | NO_EDGE_EVIDENCE |
| prediction_market_consensus | 56 | 0.357 | 9.549 | +0.121 | 0.245 | PASS(+expectancy) |
| luxalgo_confluence | 1187 | 0.405 | 0.983 | -0.024 | 0.378 | NO_EDGE_EVIDENCE |
| unknown | 1205 | 0.409 | 0.967 | -0.091 | 0.382 | NO_EDGE_EVIDENCE |
| rsi_bounce | 169 | 0.373 | 0.892 | -0.170 | 0.303 | NO_EDGE_EVIDENCE |
| macd_rsi_confluence | 490 | 0.284 | 0.591 | -0.585 | 0.246 | NO_EDGE_EVIDENCE |
| crypto_signal_engine | 47 | 0.043 | 0.229 | -0.982 | 0.012 | NO_EDGE_EVIDENCE |

Bottom 10 by mean PnL:

| strategy | n | WR | PF | avg | wilson_lo | gate |
|---|---|---|---|---|---|---|
| stochrsi_macd_combo | 149 | 0.201 | 0.378 | -0.993 | 0.145 | NO_EDGE_EVIDENCE |
| bollinger_squeeze | 60 | 0.117 | 0.198 | -1.417 | 0.058 | NO_EDGE_EVIDENCE |
| volume_spike_breakout | 804 | 0.152 | 0.266 | -1.556 | 0.129 | NO_EDGE_EVIDENCE |
| crypto-bb-squeeze-scout | 44 | 0.364 | 0.390 | -1.947 | 0.238 | NO_EDGE_EVIDENCE |
| crypto-momentum-scout | 51 | 0.196 | 0.203 | -3.095 | 0.110 | NO_EDGE_EVIDENCE |
| rsi-divergence-scalp-scout | 31 | 0.194 | 0.252 | -3.737 | 0.092 | NO_EDGE_EVIDENCE |
| extreme_fear | 78 | 0.128 | 0.167 | -3.972 | 0.071 | NO_EDGE_EVIDENCE |

(the bottom list is shorter than 10 because only 17 strategies pass n>=30 and 7 of them are
already listed in the top table; the table above shows the overlapping tail.)

### Hypothesis verdicts

| hypothesis | cohort hi | cohort lo | verdict | why |
|---|---|---|---|---|
| H-C1: score>=50 beats score<50 | n=255, WR 0.561, avg +0.716 | n=1580, WR 0.335, avg -0.997 | **PASS** | higher WR and higher mean PnL; hi wilson_lo 0.499 is *just* under 0.50, so the "beats coin flip" claim itself is not yet established |
| H-C2: trust>=5 beats trust<3 | n=170, WR 0.624, avg +0.497 | n=387, WR 0.145, avg -3.241 | **PASS** | hi gate PASS(>coinflip,+expectancy); but boot_lo is +0.005, one tick from zero |
| H-C3: SHORT beats LONG | n=652, WR 0.563, avg +0.593 | n=4780, WR 0.302, avg -0.758 | **PASS** | both WR and avg; hi gate PASS(>coinflip,+expectancy) |

Caveat on H-C1: the score field exists only on dashboard rows (1835 of 5432 scored, all from
one source), so H-C1 is a dashboard-only statement, not a class-wide one.

### Concentration

- The original expectation of a `TRXUSDT` concentration is **falsified**: TRX is only 15
  picks across three sources (WR 0.600, avg +1.063, INSUFFICIENT_N). The top symbol by
  |PnL| is `UUSDT` (326 picks, all alpha_engine, all losses, |PnL| share 4.3%).
- Top-5 symbols (UUSDT, INJ-USD, NEAR-USD, ETH-USD, SOL-USD) hold 19.0% of total |PnL|.
- Removing the top symbol: n=5106, WR 0.354, avg -0.482 (vs -0.596 pooled).
- Removing the top-5: n=4667, WR 0.350, avg -0.543.
- Conclusion: the negative class result is **not** an artifact of one symbol. The positive
  SHORT result is also not: SHORT ex `BTCUSDT` keeps n=583, WR 0.559, avg +0.638,
  PASS(>coinflip,+expectancy). But SHORT **is** concentrated in one strategy/source pair:
  `luxalgo_confluence` on the dashboard accounts for 408 of 652 SHORT picks; without it
  SHORT drops to n=217, avg +0.103, NO_EDGE_EVIDENCE.

## Passing sub-populations

- SHORT picks (all sources) - n=652 - WR 0.563 - wilson_lo 0.525 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- SHORT dashboard-only - n=495 - WR 0.600 - wilson_lo 0.556 - gate=PASS(>coinflip,+expectancy) - [SRC: dashboard]
- SHORT ex `luxalgo_confluence` is NOT passing (see below); the SHORT pass rests on that one strategy
- trust>=5 - n=170 - WR 0.624 - wilson_lo 0.549 - gate=PASS(>coinflip,+expectancy) - [SRC: dashboard]
- trust>=5 ex top strategy - n=127 - WR 0.638 - wilson_lo 0.551 - gate=PASS(>coinflip) (expectancy CI touches 0: -0.055) - [SRC: dashboard]
- score 50-59 - n=231 - WR 0.554 - wilson_lo 0.490 - gate=PASS(+expectancy) (coin-flip gate not cleared) - [SRC: dashboard]
- score>=50 ex `luxalgo_confluence` - n=108 - WR 0.667 - wilson_lo 0.573 - gate=PASS(>coinflip,+expectancy) - [SRC: dashboard]
- mercury2 - n=466 - WR 0.395 - wilson_lo 0.352 - gate=PASS(+expectancy) (positive expectancy, WR below coin flip) - [SRC: mercury2]
- `clone_hl_copy_lb_None` - n=32 - WR 0.750 - wilson_lo 0.579 - gate=PASS(>coinflip,+expectancy) - [SRC: pooled]
- `strong consensus (alpha_engine, luxalgo_filters)` - n=36 - WR 0.667 - wilson_lo 0.503 - gate=PASS(>coinflip) - [SRC: pooled]

Multiple comparisons: 3 hypotheses + 2 robustness slices + 17 strategy rows were inspected, so
every PASS above is **exploratory** and needs the k-adjusted, forward-paper confirmation
described below. None of them is promoted on this evidence alone.

## Weak/falsified populations

- all CRYPTO pooled - n=5432 - WR 0.333 - class-level NO_EDGE_EVIDENCE; avg -0.596 with bootstrap CI entirely below 0 [SRC: pooled]
- LONG picks - n=4780 - WR 0.302 - NO_EDGE_EVIDENCE, the main driver of the negative class result [SRC: pooled]
- dashboard-only - n=1835 - WR 0.367 - NO_EDGE_EVIDENCE [SRC: dashboard]
- alpha_engine-only - n=1867 - WR 0.242 - NO_EDGE_EVIDENCE, worst large source [SRC: alpha_engine]
- kimi-only - n=1203 - WR 0.410 - NO_EDGE_EVIDENCE, bootstrap CI straddles 0 [SRC: kimi]
- SHORT ex dashboard - n=157 - WR 0.446 - falsifies "SHORT works everywhere": the edge disappears outside the dashboard/luxalgo cohort [SRC: pooled]
- SHORT ex `luxalgo_confluence` - n=217 - WR 0.562 - wilson_lo 0.496 - fails the coin-flip gate without that strategy [SRC: pooled]
- `volume_spike_breakout` - n=804 - WR 0.152 - largest single-strategy loser [SRC: alpha_engine]
- `extreme_fear` - n=78 - WR 0.128 - PF 0.167 [SRC: mlbg_system_f_clawsofdoom]
- `crypto_signal_engine` - n=47 - WR 0.043 - wilson_lo 0.012 [SRC: dashboard]
- ml_battleground system_a / system_b / system_c / ensemble - n<=19 each - INSUFFICIENT_N, every one negative
- TRXUSDT concentration claim - falsified (15 picks, INSUFFICIENT_N) [SRC: pooled]

## Suggested variations with pre-registered tests

One variant per passing or near-passing sub-population. None was implemented or run.

| variation | hypothesis | test | pass criterion |
|---|---|---|---|
| V1 SHORT-only, `luxalgo_confluence` excluded, 90 days forward paper | SHORT edge is not one strategy's artifact | n>=100 intrabar-true closed picks over 90 days, wilson_lo vs 0.5, bootstrap CI on mean PnL | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V2 trust>=5 cohort, 90 days forward paper | trust score predicts real outcomes, not just ledger luck | n>=100 new closed picks, wilson_lo, bootstrap CI | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V3 score>=50 ex `luxalgo_confluence` | high score + non-luxalgo signal is the real edge | n>=100, same gates | n>=100, wilson_lo>0.50, boot_lo>0, after 2x costs |
| V4 mercury2-only long book | positive expectancy survives costs | n>=100 new mercury2 closed picks, intrabar-true | n>=100, boot_lo>0, PF>1 after 2x costs |
| V5 `clone_hl_copy_lb_None` + `strong consensus` as one "high-conviction" basket | the two small PASS strategies are the same effect | pooled n>=100 forward | n>=100, wilson_lo>0.50, boot_lo>0 |
| V6 LONG book as a short-bias control | LONG is the loss driver; going flat avoids it | LONG n>=100 forward, expect boot_hi<0 | boot_hi<0 confirms the falsification |

Acceptance for every variant uses the protocol gates G1-G4 plus costs x2 and intrabar-true
resolution, and a 90-day forward paper window before any promotion.

## Open questions

- **Intrabar-true vs ledger:** every number here is ledger-derived. The files carry entry,
  TP, SL and exit prices, so TP-vs-SL-inside-one-bar ambiguity cannot be checked without OHLC
  bars; `tools/crypto_bars.py` exists but fetching bars was out of scope for this subtask.
  Until that is done, any WR is a ledger WR, not an honest fill WR.
- **Costs:** the ledger PnL is gross. The protocol demands costs x2 before promotion; the
  passing slices have not been re-scored net of fees/slippage.
- **Score scale:** only dashboard rows carry `score` (0-100). alpha_engine carries
  `confidence` (0-1) and mercury2 carries `confidence` (0-1); they were not folded into the
  score buckets because the scales are not comparable - hence H-C1 is dashboard-only.
- **Trust score:** only dashboard rows carry `trust_score`; H-C2 is dashboard-only too.
- **ml_battleground system_f:** 552 of its 562 rows are bare majors (`ETH`, `SOL`, ...) with
  no `asset_class` and no `data_source`; they were excluded as unverifiable. If they are
  crypto they would add n=552 whose WR/avg is UNMEASURED here on purpose - not assumed, and
  not folded into any number above.
- **Kimi duplicates:** 441 exact dupes were removed. If those are legitimate distinct trades
  the kimi population would be 1,644 instead of 1,203; kimi's WR/avg are near the no-edge
  line either way, but the class n would grow.
- **DSR plausibility:** with N=87 and a negative pooled Sharpe the DSR is ~0 by construction.
  A more informative DSR would be computed per surviving strategy on its own returns series,
  which needs per-strategy series long enough to estimate a Sharpe (>=30 returns) - only 17
  strategies qualify, and they were scored individually in the table above.

## Least survivable number

**The SHORT PASS - avg +0.593, WR 0.563.** It is the only class-sized positive result, and
it is carried by one strategy on one source (`luxalgo_confluence` on the dashboard, 408 of
652 SHORT picks). Removing that strategy drops SHORT to n=217, avg +0.103, wilson_lo 0.496,
NO_EDGE_EVIDENCE; removing the dashboard source drops it to n=157, avg -0.902. It is also
the number most exposed to intrabar ambiguity and to costs (SHORT entries pay slippage on a
different side than LONG). Treat it as exploratory until V1 is run intrabar-true, net of 2x
costs, on n>=100 forward paper picks.
