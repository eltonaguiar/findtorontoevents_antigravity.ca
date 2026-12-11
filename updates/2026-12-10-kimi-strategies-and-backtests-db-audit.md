# Kimi strategies + `ejaguiar1_backtests` audit — 2026-12-10

Read-only audit. No strategy, code or DB row was changed. All numbers below were queried
live from `ejaguiar1_backtests` (mysql.50webs.com) or computed from on-disk daily bars.

## 1. Question asked

- Do any strategies in the `kimi*` folders survive as trading systems for
  stocks / crypto / bonds / ETFs / FX?
- Which backtests in `ejaguiar1_backtests` are the best candidates, per asset class,
  once methodology is checked?

## 2. Kimi strategy verdict — no

`KIMI_RISEOFTHECLAW/data/signal_tracker.db` is the only Kimi source with a real sample,
imported into `bt_backtest_trades` as strategy `kimi_signal_tracker`:

| metric | value |
|---|---|
| tracked signals | 49,954 (2026-02-17 → 2026-03-14) |
| resolved wins / losses / flat | 20,332 / 25,756 / 3,866 |
| still OPEN | 18,428 |
| win rate | **40.7 %** |
| avg win / avg loss | **+11.12 % / −19.61 %** |
| profit factor | **0.45** |
| expectancy per trade | **−5.58 %** |

It loses on both legs: it wins less than half the time *and* loses nearly twice as much
per loss as it gains per win. That is decisively negative, not marginal.

Other Kimi-named entries are untested: `Kimi Vol-Momentum Blend` and
`KimiVolatilityMomentumBlendStrategy` hold **4 closed trades between them**. The summary
table lists `kimi_signal_tracker` as 23 trades / 17.4 % WR, which understates the real
sample by ~2,000× because only a subset of rows was imported.

### 2.1 The flagship doc has no backtest behind it

`KIMI_CLAW_RESEARCH_FEB162026/strategies/high_sharpe_ratio_momentum_strategy.md` §5 is
headed *"Backtest Expectations"* and prints invented targets ("Annual Return 12-15 %",
"Sharpe 1.2+"). `high_sharpe_backtest_results.md` then presents a full year-by-year table
(14.2 % CAGR, Sharpe 1.28, DD −19.3 %, 2-decimal precision) with **no trade log, no equity
curve, no commit, no seed and no script path that produces it**. `high_sharpe_strategy.py`
downloads from yfinance at runtime and saves no run. The numbers are unverifiable and should
be treated as fabricated until a run artifact exists.

### 2.2 The one implemented rule, re-tested honestly

`baby_strategies/kimi_ema600_40_momentum.py` (EMA 40/600 crossover, long/flat) was re-run on
the real daily closes in `docs/strategy_hub/class_benchmarks/`, next-bar execution, 10 bp per
side, vs buy & hold:

| asset | bars | strategy CAGR | B&H CAGR | strat Sharpe | B&H Sharpe | strat maxDD | B&H maxDD |
|---|---|---|---|---|---|---|---|
| BTC-USD | 4,468 | 27.88 % | 29.95 % | 0.76 | 0.75 | −79.7 % | −83.4 % |
| ES_F | 6,623 | 5.96 % | 6.19 % | 0.48 | 0.41 | −34.4 % | −57.1 % |
| EURUSD_X | 5,975 | −1.65 % | −0.43 % | −0.20 | 0.02 | −45.8 % | −40.0 % |
| GLD | 5,550 | 8.84 % | 9.72 % | 0.59 | 0.60 | −39.3 % | −45.6 % |
| IWC | 5,364 | 0.96 % | 5.81 % | 0.14 | 0.35 | −50.3 % | −65.2 % |
| SPY | 8,525 | 7.81 % | 8.58 % | 0.58 | 0.54 | −34.1 % | −56.5 % |
| TLT | 6,132 | −0.63 % | 0.00 % | −0.00 | 0.07 | −37.6 % | −55.1 % |

It does **not** beat buy & hold on any asset. What it does do is cut drawdown materially on
equities (SPY −34 % vs −56 %, ES_F −34 % vs −57 %) at the cost of ~0.8-1.5 pp of CAGR. Read
it as a **risk overlay, not alpha** — and the doc's claim that it "beat BTC buy & hold
2016-2021" is not reproduced here (daily bars ≠ their 4H bars; no artifact exists for their
version either).

The `hedge_fund_quality_framework.md` in `Kimi_Agent_From Coin Flip to Hedge Fund Picks/` is
a generic standards checklist (Kelly, VaR, CVaR, CDD). Useful as a review rubric; it proposes
no testable edge.

## 3. Database audit — the summary table cannot be trusted as-is

`bt_backtest_runs_latest`: 1,622 rows.

```
<5 trades      1,441 rows   (88.8 %)
5-19             132
20-49             33
50-99              6
100-199            8
200+               2
```

Pooled trades: CRYPTO 6,041 over 1,519 rows (~4 per row), FOREX 198 over 59 rows, EQUITY 91
over 44 rows. **There are no ETF, BOND or COMMODITY rows at all.** A "winner" picked off this
table with n=4 is noise.

### 3.1 Ledger integrity defects (block promotion regardless of strategy)

1. `bt_backtest_trades.status` is unusable: `kimi_signal_tracker` rows are labelled
   `LOST` 19,720 / `OPEN` 18,428 / `WON` 11,783 / `LOSS` 19 / `WIN` 4 — two vocabularies in
   one column. Win rate must be derived from `pnl_pct` sign, never `status`.
2. **NULL-pnl flood.** `ensemble`: 39,759 rows, only 2,936 resolved (92.6 % NULL).
   `cot_positioning`: 191,607 rows, 1,903 resolved. `futures_momentum`: 458,551 rows, 43
   resolved. Unresolved rows are inflating every row count in the product.
3. **Impossible outcomes in the summary table**: `volume_spike_breakout`/UUSDT with
   `win_rate = 0.0` across 251 trades and `total_return = −627 %`; `mega_mutation_tournament`
   /AVAXUSDT at `−210 %` (a >100 % loss needs leverage or a broken PnL formula);
   `EURUSDT` filed under `CRYPTO`.
4. Win rates of 0-5 % on large samples (`cot_positioning` 0.1 %, `SCALP` 0 %, `futures_momentum`
   0 %) are not market outcomes — they are attribution or sign bugs.

### 3.2 Recomputed from the trade ledger (pnl sign, not `status`)

| strategy | resolved n | WR % | avg win % | avg loss % | PF | expectancy %/trade |
|---|---|---|---|---|---|---|
| mega_mutation_tournament | 8,130 | 63.5 | +6.12 | −3.77 | 2.83 | **+2.51** |
| momentum_breakout | 779 | 47.6 | +8.69 | −6.64 | 1.19 | +0.66 |
| ensemble | 2,936 | 39.5 | +3.57 | −1.91 | 1.22 | +0.25 |
| rsi_bounce | 343 | 36.7 | +3.75 | −2.50 | 0.89 | −0.17 |
| macd_rsi_confluence | 985 | 28.2 | +2.99 | −2.00 | 0.59 | −0.59 |
| extreme_fear | 3,124 | 35.2 | +6.59 | −5.59 | 0.75 | −0.86 |
| stochrsi_macd_combo | 609 | 10.2 | +3.00 | −2.00 | 0.38 | −0.98 |
| volume_spike_breakout | 1,688 | 16.7 | +3.72 | −2.50 | 0.31 | −1.44 |
| opposite_day | 1,994 | 5.1 | +21.46 | −7.14 | 0.34 | −4.14 |
| cot_positioning | 1,903 | 0.1 | +1.85 | −4.66 | 0.01 | −4.54 |
| kimi_signal_tracker | 49,954 | 40.7 | +11.12 | −19.61 | 0.45 | −5.58 |

Only three are positive, and only one has a sample worth arguing about.

## 4. Best candidate per asset class

**CRYPTO — `mega_mutation_tournament`** (the only one). 8,130 trades, WR 63.5 %, PF 2.83,
expectancy +2.51 %/trade. It is the only row in the DB with a large positive sample, and it
is **still not promotable**. Reasons below, in order of strength.

1. **Every fill is idealized.** In the producing artifact, all 816 post-selection `TP_HIT`
   rows exit at *exactly* `take_profit` and all 476 `SL_HIT` rows exit at *exactly*
   `stop_loss` to the cent. There is no slippage, no fee column, no intrabar method. The
   declared R:R is a flat 1.83 on every trade, so the breakeven hit rate is 35.4 % and the
   entire +2.51 % is a function of the bracket geometry and the TP-touch rate. `pnl_pct` is a
   **gross, best-case** number and nothing in the ledger says otherwise.
2. **Entry time is not recorded — it is a write stamp.** `timestamp == generated_at` on
   **1,404 / 1,404** rows, and 1,257 of those are within 60 s of `closed_at`. So for ~90 % of
   the ledger the "entry time" is the moment the row was written (usually at close), not when
   the position opened. The DB's `entry_time`/`exit_time` are NULL for the same structural
   reason. Any "post-selection" split is therefore a *close-date* proxy, not proof that the
   trade was opened after selection. See §4.1 — I initially reported that no OOS test was
   possible; the artifact does carry close dates, so a weaker test is possible, and I ran it.
3. **Only 8 symbols, and two of them lose.** AVAX −0.92 %/trade over 218 trades (PF 0.55) and
   DOT −0.01 % over 169 (PF 1.00) are not edge; the result rides on ENA +6.59 %, JUP +4.73 %,
   ADA +3.53 %, STX +3.24 %. The shape is a per-symbol fit, not a general crypto edge.
4. **The trial count exists, and it is large.** I originally wrote that no trial count was
   available. That was wrong: `genome/data/tournament_results.json` records
   `n_mutations=1000 × n_symbols=33 = 33,000 backtests`, seed 42, generated
   **2026-05-01T07:03Z**. The top-50 combos hold **310 trades total** (median 6, max 10).
   With 33,000 trials the multiple-testing bar is roughly p < 1.5e-6 per test; a 5-of-6 combo
   (p ≈ 0.109) is nowhere near it.

#### 4.0 The "deflated Sharpe" in the producer is not a correction

`genome/mega_mutation_tournament.py:1006-1021` computes
`expected_max = sharpe_std * sqrt(2·ln(n_mutations))` with `n_mutations = 1000`, although
**33,000** trials were run; and it stores `survives_dsr = dsr_pval > 0.50`. Two defects:

- **`dsr_pval` is not a p-value.** It is `Φ(stat)`. I reproduced combo 0 exactly: obs Sharpe
  53.726, `sharpe_std` 6.97, expected-max 25.90, se 6.94, stat 4.01, `Φ = 0.99997`, stored
  `dsr_pval = 1.0`. So the field is a *confidence*, and `> 0.50` means "beats the expected max
  at 50 % confidence" — a coin flip, not a 5 % bar. Read as a p-value it is backwards.
- **The deflation input understates the search.** Substituting the real 33,000 trials raises
  expected-max from 25.90 to 31.78 on the same Sharpe scale.

Only **3 of the 50** exported combos clear even that lenient 0.50 bar. Note this is worse than
it sounds: the live tracker's eight `WINNING_COMBOS` (`macd_rsi_m048/m084/m017`,
`ema_momentum_m006`) do **not appear** in the 2026-05-01 top-50, whose winners are
`bb_overbought_short_m003_…` (FILUSDT, PF 19.3 on **5 trades**), `bb_squeeze_momentum_m030_…`
etc. The tournament artifact and the live ledger are not the same selection.

#### 4.1 The OOS test that *is* possible, and what it shows

`genome/data/closed_picks.json` (1,404 rows, 8 symbols, `source_system = mega_mutation`) is the
producing artifact behind the DB ledger. It reproduces the DB aggregate **exactly** — n=1,404,
WR 63.6 %, avg win +6.12 %, avg loss −3.81 %, PF 2.81, expectancy +2.51 % — so the DB's 8,130
rows are a ~5.8× superset of this same pipeline, not a different one. Unlike the DB copy, the
artifact keeps `closed_at`, so a close-date split can be run:

| cut (by close date vs selection 2026-05-01) | n | WR | PF | exp %/trade |
|---|---|---|---|---|
| before selection | 98 | 69.0 | 3.65 | +2.89 |
| after selection | 1,306 | 63.2 | 2.76 | +2.48 |
| 2026-08 | 219 | 53.9 | 1.69 | +0.83 |
| 2026-09 | 148 | 54.1 | 2.32 | +2.54 |
| 2026-10 | 224 | 66.1 | 3.04 | +3.51 |
| 2026-11 | 196 | 75.5 | 4.31 | +3.76 |
| 2026-12 | 58 | 65.5 | 2.36 | +2.28 |

Post-selection t = 16.3 and the hit rate is 18.5 σ above the 38.3 % breakeven implied by the
realized win/loss sizes (p ≈ 2e-76). Every month is positive; there is no decay signature.
By mutation, `macd_rsi_m048` +3.29 % (n=626), `macd_rsi_m084` +6.59 % (n=114),
`macd_rsi_m017` +3.53 % (n=177) — but **`ema_momentum_m006` is −0.52 % (n=387, PF 0.73)**.
That last number independently reproduces the prior peer review's recompute of m006
(PF 0.73, WR 48 %, n=359), which is a good sign for both analyses.

**What this does and does not establish.** It establishes that the closed-trade stream is
consistently positive out to December and is not a one-month artifact. It does **not**
establish a tradable edge, because (a) entry times are write stamps, so "closed after" cannot
be converted into "opened after", (b) fills are idealized at the bracket level with no cost,
and (c) `reports/MEGA_MUTATION_BRIDGE_CANDIDATE_2026-06-05.md` documents that
`created_at = NULL` rows in this pipeline are synthetic/replay, and the earlier peer review
found 21 of 50 (42 %) of its "forward" set were exactly that. The correct disposition is
**PROMISING BUT UNPROVEN — OBSERVE**: worth a costed forward test, not a promotion.

A prior independent review reaches the same place from a different direction:
`final_v2/finpredict-v2/04_peer_reviews/FP1_flaxen_hair_mega_mutation.md` verdicts the
"proven" claim **FAIL — NOT PROVED** (selection 8-of-33,000, proof sample n=6-9, 42 % replay
contamination, 13 of 24 forward `TP_HIT`s never reached their TP). Anyone re-auditing this
strategy should read that file before rederiving it.

**EQUITY** — nothing. 44 rows / 91 pooled trades. No candidate exists at usable sample.

**FOREX** — nothing. Best named entry `forex_zscore_200d_fade`, 85 trades, WR 9.4 %.

**ETF / BOND / COMMODITY** — absent from the summary table entirely.

**Disciplined pipelines agree.** `pattern_candidates` (62 rows) ends every candidate at
`DEAD_*`, `SUPERSEDED`, `REBUILT_INDEP` or `MARGINAL`. Its best OOS result is
`three_white_soldiers_4h` h=18: OOS n=16,263, excess +0.534 %, t=6.53, fold-match 3/3 in six
of ten phases — verdict `MARGINAL_TAIL`. `bear_marubozu_4h` h=6: OOS n=1,405, +0.515 %,
t=3.33 — `MARGINAL_LEAD`. `bt_ml_metrics` has `edge_pass = 0` on all 19 rows; the largest
honest ML run (16-ETF basket, n=2,125) has Sharpe 0.036. `at_large_backtest_results` and
`at_incubator_backtest_results` hold no run at n ≥ 50.

## 5. Recommended actions (in order)

1. **Fix the ledger before adding strategies.** Resolve or quarantine NULL-pnl rows, unify the
   `status` vocabulary, and reject `|return| > 100 %` without a leverage field. Every promotion
   gate downstream is reading this table.
2. **Do not promote any Kimi strategy.** `kimi_signal_tracker` is −5.58 %/trade on 49,954
   signals; the rest have ≤4 closed trades.
3. **`mega_mutation_tournament`: run one costed, intrabar-honest forward test — do not promote
   first.** The two things I asked for earlier (timestamp, trial count) already exist:
   timestamps in `genome/data/closed_picks.json`, trial count = 33,000 in
   `genome/data/tournament_results.json`. What is missing is the fill model. Until `TP_HIT`
   means "TP reached and filled with slippage" rather than "TP price recorded exactly", the
   +2.51 % is an upper bound.
4. **Fix the DSR filter or stop calling it one.** `dsr_pval` stores `Φ(stat)` and is compared
   with `> 0.50`; the null uses 1,000 mutations instead of 33,000. Either invert the field name
   and set a real threshold, or label the output "unadjusted". — **DONE 2026-12-11**, see §8.1.
5. **Drop `ema_momentum_m006` from the live set** on its own numbers: −0.52 %/trade over 387
   trades (PF 0.73), independently confirmed by the FP1 review. It is carrying 30 % of the
   ledger's volume at a loss.
6. **Treat `three_white_soldiers_4h` h=18 as the only pattern worth a forward test** — it is
   the one row with both large OOS n and t > 6, and it is still marked marginal.
   *Update 2026-12-11:* the `mega_mutation` costed re-run (§8.2) failed for a harder reason than
   fills — its recorded prices are not market prices — so do not spend the forward-test budget
   there either.
7. **Cost of record**: no row in either ledger states whether costs are inside `pnl_pct`.
   Until that is explicit, every positive expectancy above is a gross number.

## 6. Reproduction

```python
# summary
SELECT strategy, SUM(total_trades) n, SUM(wins) w FROM bt_backtest_runs_latest
GROUP BY strategy HAVING n >= 20 ORDER BY n DESC;

# ledger truth (ignore status)
SELECT COUNT(*), SUM(pnl_pct>0), SUM(pnl_pct<0), AVG(pnl_pct)
FROM bt_backtest_trades WHERE strategy = 'kimi_signal_tracker';
```

EMA 40/600 re-test: script at `/tmp/kimi_ema_test.py` in this session; inputs are
`docs/strategy_hub/class_benchmarks/*_1d.csv`. Do not run a full scan of
`bt_backtest_trades` (33.8 M rows) — it drops the shared MySQL connection; always filter on
`strategy` or `symbol` (both indexed).

`mega_mutation` OOS split (no DB needed — the artifact has the dates the DB import dropped):

```python
import json, datetime as dt, statistics
rows = json.load(open("genome/data/closed_picks.json"))
SEL  = dt.datetime(2026, 5, 1, 7, 3, tzinfo=dt.timezone.utc)   # tournament_results.json:generated_at
post = [r for r in rows if dt.datetime.fromisoformat(r["closed_at"]) >= SEL]
p    = [r["pnl_pct"] for r in post]
print(len(p), round(statistics.mean(p), 3), round(100*sum(x>0 for x in p)/len(p), 1))
```

## 7. Correction log (same session, after the first version of this file)

Three statements in the first draft were wrong and are corrected above:

| First draft said | Actually |
|---|---|
| "no trial count is available" | 33,000 backtests (1,000 × 33), seed 42, 2026-05-01, in `genome/data/tournament_results.json` |
| "entry/exit times NULL ⇒ no OOS test is possible" | The DB copy dropped them, but `genome/data/closed_picks.json` keeps `closed_at`, so a close-date split is possible — and positive (§4.1). Entry time is still unrecoverable (write stamp). |
| "+2.51 %/trade is possibly a real edge" | It is a **gross, idealized-fill** upper bound: every exit equals TP or SL to the cent, R:R is a flat 1.83, no costs |

What got *stronger*, not weaker: the `ema_momentum_m006` sub-strategy is negative on 387
trades, and the DSR filter in the producer is inverted (Φ, not p) and under-deflates by the
trial count.

## 8. Follow-up results (2026-12-11)

### 8.1 DSR filter — fixed, and the verdict hardens

`genome/mega_mutation_tournament.py` (~1010) had two defects: the null used `n_mutations`
(1,000) instead of `total_backtests` (33,000), and `survives_dsr` was tested with
`dsr_pval > 0.50` on a field that stores Φ(z), i.e. the probability of real edge.

Recomputing the stored top-50 with the corrected formula:

| | expected max Sharpe | survive 0.95 |
|---|---|---|
| 1,000 trials (old) | 25.90 | 1/50 |
| 33,000 trials (fixed) | **31.78** | **1/50** |

Only one combo clears the 95 % gate: `bb_overbought_short_m003_c580dd786f` on `FILUSDT`,
Sharpe 53.7 — on **5 trades**. The median corrected probability across the top 50 is 0.0000
(CDF underflows). The old file's `survives_dsr = 3` was itself an artifact of the 0.50
threshold; at any honest threshold the tournament produces zero promotable combos.

Caveat: `sharpe_std` is estimated from the top 50 only (selection-biased upward), which inflates
`expected_max` and makes this test *conservative*. It was already failing.

### 8.2 Costed, intrabar-honest forward test — fails on the data, not on the fills

`tools/mega_mutation_costed_rerun.py` re-resolves all 1,404 ledger rows against real 4h bars
(`tools/crypto_bars.py` failover chain, 8 symbols, 1,649 bars each):

- entry at the **next bar open** + 5 bp slippage (the recorded `entry_price` is not assumed
  attainable)
- exit on the first bar whose high/low touches TP or SL; same-bar ambiguity takes the SL;
  a gap through a level fills at the bar open
- 5 bp fee + 5 bp slippage per side (20 bp round trip); 30-day forced close

Result across all 1,404 rows:

| | win rate | PF | expectancy | t | total |
|---|---|---|---|---|---|
| ledger's own claims | 63.6 % | 2.81 | **+2.509 %** | 17.2 | +3,523 % |
| same levels, real bars, gross | 6.2 % | 0.96 | −0.008 % | −0.2 | −11.5 % |
| same levels, real bars, costed | 5.8 % | 0.47 | **−0.208 %** | −5.1 | −292 % |

The reason is not the fill model. **The ledger's prices are not market prices.** Matching each
recorded `entry_price` to the real 4h close at its timestamp:

| symbol | n | median ratio | mean \|dev\| | within 1 % |
|---|---|---|---|---|
| ADAUSDT | 180 | 1.102 | 18.1 % | 3.3 % |
| AVAXUSDT | 233 | 1.029 | 11.5 % | 3.0 % |
| DOTUSDT | 176 | 1.066 | 12.5 % | 2.3 % |
| ENAUSDT | 128 | 1.112 | 24.7 % | 0.8 % |
| JUPUSDT | 161 | 1.014 | 17.2 % | 1.9 % |
| RENDERUSDT | 184 | 1.077 | 11.9 % | 1.1 % |
| STXUSDT | 158 | 1.088 | 20.4 % | 0.6 % |
| WIFUSDT | 184 | 1.083 | 15.5 % | 0.5 % |

Only 0.5–3.3 % of entries are within 1 % of the real price. Ratios range 0.46–1.73 within a
single symbol, so it is not a constant scale factor or a contract multiplier — the price series
the tournament traded is synthetic or from a different source. A 39 % gap example:
`ENAUSDT` 2026-04-21 records `entry_price 0.0801` while the market was `0.1112`.

The machinery is not the problem: on the 25 picks whose prices *do* match within 1 %, the
re-simulation reproduces the ledger's TP/SL outcome on 20/25, and all 5 disagreements are rows
the ledger marked `EXPIRED` that real bars later resolved.

**Consequence.** The +2.51 %/trade cannot be reproduced, costed or not, because there is no
price level to test. `mega_mutation` is not a candidate; it is not even a measurable one. The
next useful step is to fix the price source in the producer, not to tune fills.

Reproduce:

```
python3 tools/mega_mutation_costed_rerun.py            # price-integrity table + costed re-run
python3 tools/genome_ledger_price_integrity.py         # same test across every genome ledger
python3 -m pytest tests/test_mega_mutation_kline_order.py -q   # kline ordering regression
python3 -c "import json;print(json.load(open('genome/data/tournament_results.json'))['config'])"
```

### 8.3 Root cause found: the price source, not the fills

`genome/mega_mutation_live_tracker.py` builds every entry from `closes[-1]` of a 100-bar
fetch. Binance returns oldest-first, but the **Bybit and KuCoin fallbacks return
newest-first**, and `_klines_from_raw()` copied rows through in provider order. On any run
where Binance was unreachable, `closes[-1]` was therefore the *oldest* of the 100 bars —
about 99 bars (~16 days at 4h) stale — and `closes[-2]`, RSI, ATR, MACD, EMA and the
Bollinger Bands were all computed on a time-reversed series.

Signature: **564 of 1,404 picks (40 %) price at exactly 99 bars before the signal bar**, and
99.7 % match a real close within 0.2 % at *some* offset (median offset 99). Fixed by sorting
rows by open time in `_klines_from_raw()` (the single conversion point for all three
providers) plus an 8-hour staleness guard in `generate_picks()` that skips a symbol rather
than record an entry off a stale window. 4 regression tests; live and forced-Bybit-path
checks both now return chronological data with `closes[-1]` equal to the live ticker.
See `updates/2026-12-11-mega-mutation-stale-price-fix.md`.

### 8.4 Sweep: is any other genome ledger affected?

`tools/genome_ledger_price_integrity.py` runs the same test — recorded `entry_price` vs the
real 4h close at that timestamp, plus the best-matching bar offset — across every
price-bearing ledger in `genome/data`. Results in
`reports/genome_ledger_price_integrity.json`:

| ledger | rows | within 1 % | mean \|dev\| | median offset | verdict |
|---|---|---|---|---|---|
| `closed_picks.json` | 1,404 | 1.8 % | 15.9 % | 99 bars | **STALE_99_BARS** |
| `mega_mutation_picks.json` (tracker state) | 1,404 | 1.8 % | 15.9 % | 99 bars | **STALE_99_BARS** |
| `mutation_lab_picks.json` | 17 | 76.5 % | 9.56 % | 0 | MINOR_DEVIATION |
| `pumpwatch_v2_picks.json` | 12 | 83.3 % | 0.53 % | 0 | MINOR_DEVIATION |
| `signal_engine_mutation_picks.json` | 30 | 100 % | 0.30 % | 0 | OK |
| `trusted_genome_picks_live.json` | 25 | 100 % | 0.13 % | 0 | OK |
| `dna_winner_picks.json` | 17 | 100 % | 0.40 % | 0 | OK |

The defect is **confined to the mega-mutation tracker** — its raw state and the exported
`closed_picks.json` are the same 1,404 rows and carry the same 99-bar offset. Every other
ledger with enough rows prices correctly, so this was a single-provider-ordering bug, not a
systemic price-source problem. 16 ledgers hold fewer than 10 rows and were not judged.
`gp_active_picks.json` (43 rows) has no usable timestamp and could not be checked.
