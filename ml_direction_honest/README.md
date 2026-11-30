# Honest next-bar direction model (built 2026-11-30, audited same day)

Two leak-free, walk-forward harnesses answering one question: **is there a usable ML edge in
direction prediction with data we already have?** Answer in both: **no** — and after the audit
below, the honest version is "no edge that survives real costs and independent observations",
not "no edge is possible".

## Method (why there is no look-ahead)

1. **Features at bar `t` use only bars `<= t`** — lagged returns, rolling volatility, MA distances,
   RSI-14, z-scores, distance from 20-bar high/low, vol ratio, high-low range, funding, calendar flags.
2. **Labels use only future bars** — daily: `close[t+1]/close[t]-1 > 0`; 4h: triple-barrier
   TP-first / SL-first / timeout from bar `t+1` onward.
3. **Expanding walk-forward** — the model that scores a block is trained only on earlier bars
   (`MIN_TRAIN = 500`, refit every 63 bars; 4h: `min_train=2000`, purge gap + embargo).
4. **Baselines** — always-up, momentum, majority class. A model that cannot beat always-up has no edge.
5. **Synthetic leakage tests** run in-process: train-on-future must fail, shuffled labels must fail.

## 2026-11-30 audit — four defects found and fixed

Prompted by an external review ("zero configurations passed the thresholds is not proof; check
compounding, cost realism, overlapping horizons and repeated testing"). All four were real here:

| Defect | What was wrong | Effect | Fix |
|---|---|---|---|
| **Overlapping horizons** | 4h harness scored the 6-bar forward return at *every* bar | neighbouring observations share 5/6 bars; t-stats and DSR inflated ~√6 ≈ 2.45× | block trades: decide at `t`, hold 6 bars, next decision at `t+6` |
| **Compounding** | 4h reported arithmetic means only; daily compounded **pooled cross-symbol rows** as one account | daily compounded total read **+450,728,162%** — pure artifact of ordering 186 symbols in one column | 4h: compound the per-symbol block equity; daily: compound per symbol, then average |
| **Costs** | daily: `# ... no costs` in the scoring code; 4h: `--cost-bps 20` was a no-op | real cost is `ROUND_TRIP_FEE 20bp + 2×slippage` = **26bp BTCUSDT, 30–40bp tier-2** | daily now charges 13bp per unit of position change; 4h reports the actual per-symbol cost |
| **Repeated testing** | DSR called with `n_trials=10` while 40 symbol-folds were scored; DSR returned **0.95 from a 2-trade sample** | multiplicity under-penalised; noise presented as significance | `n_trials = symbols × folds × model targets` (120 here); DSR suppressed below 30 block trades |

Outside check via **g4f.dev** (`nvidia/nemotron-3-ultra-550b-a55b`) independently ranked the overlap
issue first and put the inflation at ~√6, matching what the code change measures.

## Result 1 — daily bars, 186 symbols, 333,519 out-of-sample observations

| model | accuracy | AUC | gross bp/day | **net bp/day (26bp RT)** | turnover/day | net t | median per-symbol net |
|---|---|---|---|---|---|---|---|
| always-up (= buy & hold) | 0.5141 | 0.5166 | +2.49 | **+2.47** | 0.002 | 7.05 | +5.2% |
| momentum | 0.4903 | 0.4901 | −2.20 | **−15.45** | 1.019 | −44.0 | −89.7% |
| logistic | 0.5086 | 0.5118 | +1.13 | **−4.73** | 0.451 | −13.5 | −56.6% |

The +1.13 bp/day that looked like weak skill is **gone once the 26 bp round trip is charged**: the
model flips position 0.45 times a day, so it pays ~5.9 bp/day in costs against a 1.1 bp/day gross
edge. Only 2.7% of symbols finish positive. The only positive line is buy-and-hold, which is beta.

## Result 2 — 4h crypto, symmetric long/short, 2020→2026, non-overlapping block trades

14k–15k bars per pair (`data/cache/binance_4h_ext`, backfilled from Binance Vision), 102 features,
5 scored folds per symbol including the 2022 bear fold, 26–40 bp round trip, rule = **long if
calibrated P(up) > 0.5 else short** (re-run 2026-11-30; the earlier long-only run fired almost no
trades, so short-side skill was unmeasured).

| symbol | acc | majority acc | predicted-UP share | net bp/trade | t | hit | long n / bps | short n / bps | bear fold bps | positive folds |
|---|---|---|---|---|---|---|---|---|---|---|
| BTCUSDT | 0.818 | 0.820 | 0.003 | −23.3 | −3.92 | 0.430 | 4 / −120.0 | 2048 / −23.1 | +2.6 | 1/5 |
| ETHUSDT | 0.803 | 0.831 | 0.080 | −10.9 | −1.36 | 0.452 | 172 / +15.9 | 1880 / −13.3 | +5.2 | 1/5 |
| BNBUSDT | 0.833 | 0.833 | 0.000 | −27.6 | −4.19 | 0.429 | 0 / — | 2052 / −27.6 | −9.5 | 0/5 |
| SOLUSDT | 0.824 | 0.829 | 0.008 | −23.6 | −2.04 | 0.473 | 15 / −60.7 | 1861 / −23.3 | +45.0 | 1/5 |
| XRPUSDT | 0.801 | 0.816 | 0.027 | −32.3 | −3.56 | 0.455 | 49 / −74.4 | 2003 / −31.3 | −9.2 | 0/5 |
| ADAUSDT | 0.833 | 0.836 | 0.004 | −23.2 | −2.30 | 0.465 | 14 / −49.6 | 2038 / −23.0 | +6.4 | 2/5 |
| DOGEUSDT | 0.827 | 0.827 | 0.000 | −31.7 | −3.00 | 0.453 | 0 / — | 2052 / −31.7 | −14.7 | 0/5 |
| DOTUSDT | 0.816 | 0.853 | 0.046 | −29.0 | −2.92 | 0.464 | 91 / −141.6 | 1777 / −23.2 | −40.2 | 0/5 |
| AVAXUSDT | 0.817 | 0.822 | 0.009 | −26.8 | −2.31 | 0.459 | 20 / −189.3 | 1820 / −25.0 | +23.5 | 1/5 |
| LINKUSDT | 0.798 | 0.830 | 0.061 | −29.8 | −2.97 | 0.460 | 118 / −27.1 | 1934 / −29.9 | −11.2 | 0/5 |

Three facts matter here:

1. **The 0.80–0.83 "accuracy" is the base rate, not skill.** UP-vs-not is imbalanced (TP-first is
   ~17% of bars), so always predicting "not up" scores 0.82–0.85. The model is *below* that floor on
   all 10 symbols (lift −0.002 to −0.035). The pre-fix `c1` criterion compared binary accuracy to
   3-class trivial baselines, which is why it passed; it now compares to the binary majority class and fails.
2. **The classifier almost never says UP** (0.0–8.0% of bars), so the symmetric rule is ~97.6% short.
   In a market that rose over most of 2020→2026 that is structurally losing: −10.9 to −32.3 bp/trade,
   t between −1.4 and −4.2, hit 0.43–0.47. The long leg is too rare to rescue it.
3. **The bear fold now actually tests something** — it trains on 2,475–4,065 pre-2022 bars instead of
   400, and tests the full 2022. It is positive on 5 of 10 symbols (+2.6 to +45.0 bps) and negative on
   the other 5, which is what a null looks like. C5 (bear positive and ≥4 fold positives) fails on all 10.

## Result 3 — volatility/magnitude sizing (`vol_sizing.py`)

Same data and walk-forward, target = forward 6-bar realized variation in bps. This is **risk control,
not alpha**: it does not predict direction.

| metric | value |
|---|---|
| OOS rows | 128,648 across 10 pairs |
| MAE model / constant / trailing-20 | **159.8** / 186.8 / 174.4 bps |
| R² | **0.311** |
| Spearman IC | **0.621** |
| Realized vol by predicted quintile (Q1→Q5) | 194 → 285 → 350 → 422 → 644 bps (monotone) |
| Vol-targeted ann vol (pooled) | 91.9% → **71.9%** |
| Vol-of-vol (60-bar) | 42.3 → **16.9** (−60%) |
| Max drawdown (long-only exposure) | −88.5% → **−84.2%** |

Per symbol: IC 0.52–0.65, R² 0.21–0.33; drawdown improves on 6 of 10 (BTC −77→−65%, ETH −81→−71%,
BNB −72→−63%, SOL −97→−86%) and worsens slightly on 4 (ADA, DOT, AVAX, XRP). Volatility is
predictable; direction is not. Caveats are in the artifact: 1-bar returns, no rebalancing cost.

## Verdict

- **Direction: no tradable edge** in either harness. Gross skill is ≤ +1.1 bp/day and costs are
  13–26 bp per round trip; the 4h model's headline accuracy is the majority-class rate.
- **Costs, not accuracy, are the binding constraint** — consistent with the peer five-lab result
  (Kilo: direction AUC ~0.52 everywhere, magnitude R² 0.12–0.26). Magnitude/volatility is where the
  remaining signal is; direction is not.
- What the audit does **not** say: that no ML strategy can work. It says *this* feature set, *these*
  costs and *these* horizons produce nothing, with the statistics now computed honestly.

## Remaining limitations

- The walk-forward yields **5 folds** (4 expanding + bear), not the 6 the preregistration names, because
  `WalkForwardSplit(n_splits=5)` emits 4 core folds. C5 is evaluated as "bear positive and ≥4 fold
  positives"; with 5 folds that is stricter than the literal wording, and it fails everywhere.
- The bear fold's train window is 2020-01→2021-12 for BTC/ETH/BNB/XRP/ADA/DOGE/LINK and shorter for
  SOL/DOT/AVAX (listing dates). It is a single 2022 path, not a distribution of bear regimes.
- Long leg is not economically meaningful (0–172 trades vs ~2,000 shorts); short-side skill is now
  measured and negative.
- 4h magnitude R²(h6) = −0.007 (no skill in this triple-barrier setup), unlike the peer magnitude labs;
  the vol-sizing target is different (realized variation, not signed return) and does work.
- Daily panel is 1-bar horizon, so no overlap issue; but it rebalances daily, which is why the cost
  drag (5.9 bp/day) dominates a 1 bp/day gross edge.
- 4h magnitude R²(h6) = −0.007 (no skill in this triple-barrier setup), unlike the peer magnitude labs.
- Daily panel is 1-bar horizon, so no overlap issue; but it rebalances daily, which is why the cost
  drag (5.9 bp/day) dominates a 1 bp/day gross edge.

## Files

- `ml_direction_honest/walkforward.py` — daily-bar pipeline (`/usr/bin/python3 ml_direction_honest/walkforward.py [--quick]`).
- `ml_direction_honest/run.py` — 4h triple-barrier pipeline (`/usr/bin/python3 ml_direction_honest/run.py`), writes `artifacts/latest.{json,md}`.
- `reports/ml_direction_walkforward_2026-11-30.json` — daily metrics per model/class/symbol, now with `mean_daily_pnl_bp_net_26bp`, `turnover_per_day` and per-symbol compounded returns.
- `ml_direction_honest/artifacts/latest.json` — 4h metrics incl. `direction_binary.blocks` (non-overlapping stats), `blocks_long_side` / `blocks_short_side`, `criteria` (c1–c8) and `config.cost_bps_round_trip`.
- `ml_direction_honest/vol_sizing.py` — volatility/sizing model (`/usr/bin/python3 ml_direction_honest/vol_sizing.py`), writes `artifacts/vol_sizing_latest.{json,md}`.
- `tools/fetch_binance_4h_history.py` — Binance Vision backfill that produced `data/cache/binance_4h_ext` (2020→2026; cache is gitignored, the fetcher is committed).

## Earlier fixes (same day, before the audit)

1. `run.py` resolves `--data-dir` against `REPO_ROOT` and aborts on zero symbols (it used to write a
   "successful" artifact with 0 bars).
2. `features.py` drops duplicate labels (`rsi_14`, `funding_*`) that made XGBoost raise.
3. `train.py` keeps the binary classifier and reads UP probabilities from `clf_bin`, not from the
   3-class model's P(FLAT) column.
4. `stats.deflated_sharpe_proxy` returns 0.0 below 2 observations; report writer coerces numpy scalars.

## Production hook — sizing overlay (2026-11-30)

`alpha_engine/vol_target_overlay.py` turns a forecast into a size multiplier,
`w = clip(target_bps / forecast_bps, 0.25, 2.0)`; a missing forecast returns 1.0 rather than
silently shrinking a position. `ml_direction_honest/vol_forecast_live.py` fits the model on all
labelled bars, forecasts the next 6-bar realized vol, and applies the overlay to live picks.
First live run: 10/10 symbols, 2/2 picks covered, multipliers 1.03–1.13, notional
400.00 → 433.72 at a $10,000 book. This scales **risk only** — it does not resurrect a
directional edge.

## Funding carry is not free (2026-11-30)

`ml_direction_honest/funding_carry_net.py` charges four taker legs, two slippage crossings per
round turn and a wallet transfer (53 bp) against the funding received. Over the last year:
12/21 symbols had positive mean funding, **0/21 are net-positive at a 30-day hold**, and the best
(LINK) needs 41.6 days just to break even.
