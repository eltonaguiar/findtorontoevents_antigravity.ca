# ML 4h harness — symmetric rule, real bear fold, honest C5, volatility sizing

**Date:** 2026-11-30
**Branch:** `ml/honest-4h-symmetric-vol-sizing-20261130` (cut from `fix/litellm-free-first-20261127`; one commit on it, **not pushed**)
**Path:** `ml_direction_honest/` + `tools/fetch_binance_4h_history.py`
**Status:** work complete, verified by rerun. Nothing written to MySQL.

---

## 1. What was broken

Four things, all found by reading the code against its own output.

### 1.1 The bear fold had no pre-bear history

`data/cache/binance_4h/*` started **2021-11-22**. The harness drops `WARMUP_BARS = 300` (50 days of
4h bars), so the first usable feature row was **2022-01-11** — nine days *after* the bear fold's test
window begins. The fold's train slice was therefore `[0:400]` = **2022-01-11 → 2022-03-18**, and its
test window started 2022-03-22. In other words the "bear fold" learned from the first nine weeks of
the bear market and then tested the rest of it.

Consequence: criterion **C5** ("net expectancy positive in ≥4 of 6 folds including the bear fold")
was being evaluated on a 400-bar, in-regime-trained model. Any verdict from it was uninformative.

### 1.2 The rule was long-only, so short-side skill was never measured

`run.py` accumulated block trades only when `pred["pred_bin"] == 1`, and `evaluate.py` did the same
for per-fold net expectancy. After isotonic calibration the binary classifier almost never predicts
UP, so most folds fired **zero** trades and were reported as `net_bps = 0.0`. C5 then read those as
"not positive" — scoring *no trade* as *losing*. Two of ten symbols had any long trades at all.

### 1.3 C1 compared binary accuracy to 3-class baselines

```python
c1 = pooled_ci[0] > best_trivial_acc + 0.02   # best_trivial_acc from 3-class labels
```
Pooled accuracy is binary (UP-vs-not). UP-vs-not is imbalanced: TP-first is ~17% of bars, so
always predicting "not up" scores **0.82–0.85**. Comparing 0.83 against a 3-class majority baseline
(~0.4–0.5) made an always-"not up" classifier look like a 30-point win, and C1 passed.

### 1.4 Volatility was never modelled

The magnitude regressors predict *signed* forward log-return, which has R² ≈ −0.007 here. Forward
*realized variation* is a different and far more predictable target, and nothing used it.

---

## 2. What changed

| File | Change |
|---|---|
| `tools/fetch_binance_4h_history.py` | **new.** Downloads Binance Vision monthly 4h klines, auto-detects header-less CSVs and the 2025 µs timestamp switch, merges with the existing cache, writes `data/cache/binance_4h_ext`. |
| `data/cache/binance_4h_ext/` | **new data** (gitignored): 15,102 bars for BTC/ETH/BNB/XRP/ADA/DOGE/LINK from 2020-01-01; 13.5k–13.8k for SOL/DOT/AVAX from their listing dates. |
| `run.py` | block trades now use the **symmetric** rule (`side = +1 if calibrated P(up) > 0.5 else −1`) and accumulate `all_returns_net`, `all_returns_long`, `all_returns_short`; `config.signal_rule` and per-fold `net_bps_sym` / `n_trades_sym` written; `criteria` block passed through to JSON; MD prints base rate, majority accuracy and predicted-UP share. |
| `evaluate.py` | `FoldMetrics` gains `net_expectancy_bps_sym` / `n_trades_sym`; `aggregate_results` gains `all_returns_long` / `all_returns_short` (defaulted, at the end of the signature so existing callers are unaffected) and reports `blocks_long_side` / `blocks_short_side`; **C1** compares to the binary majority class; **C5** requires the bear fold itself to be positive among ≥4 positive traded folds; `criteria` dict emitted. |
| `vol_sizing.py` | **new.** Walk-forward HistGradientBoosting regressor for forward 6-bar realized variation; baselines constant and trailing-20; sizing `w = clip(target/pred, 0.25, 2.0)` mean-normalised; quintile monotonicity check; artifacts `vol_sizing_latest.{json,md}`. |

Data span after backfill changes fold geometry: 5 scored folds per symbol (4 expanding + bear), bear
train **2,475–4,065 bars** instead of 400.

---

## 3. Machine-learning algorithms tried (full inventory)

| Where | Algorithm | Role | Outcome |
|---|---|---|---|
| `run.py` / `train.py` | **XGBoost `multi:softprob`, 3 classes, depth 3, 300 trees, inverse-frequency weights** | TP-first / SL-first / timeout | Macro-F1 ≈ baseline; no usable edge |
| `train.py` | **XGBoost `binary:logistic`, `scale_pos_weight`** | UP-vs-not direction | Predicts UP on 0.0–8.0% of bars |
| `train.py` | **Isotonic regression** on the last 20% of train | probability calibration | Pushes P(up) below 0.5 almost always (the reason long-only fired ~0 trades) |
| `train.py` | **XGBoost `reg:squarederror` ×2** | signed forward log-return at h=6, h=20 | R² ≈ −0.007 (no skill) |
| `evaluate.py` | momentum-20, Donchian-20, buy-and-hold, persistence, always-up, majority-class | baselines | All baselines beat the model net of cost |
| `evaluate.py` | shuffled-label null, permutation importance, block bootstrap, BH, DSR/PBO proxy | significance | No family survives correction |
| `walkforward.py` | **LogisticRegression** (standardised, C=0.5) + **HistGradientBoostingClassifier** | daily 1-bar direction, 186 symbols | logit net **−4.73 bp/day** (t −13.5); always-up +2.47 bp/day |
| `vol_sizing.py` | **HistGradientBoostingRegressor** (depth 3, 150 iters) | forward 6-bar realized variation | **R² 0.311, IC 0.621**, MAE 159.8 vs 186.8 constant / 174.4 trailing |
| peer `mlalt/` (external, not in this repo) | 60-config grid: linear, tree, boosting × 5 feature sets × 4 horizons | reference only | 0/60 pass; their controls: +120bp/day planted detected (t 18.6), +20bp/day not (t 1.84) |

Nothing here is a neural net. That is deliberate: 15k bars per pair cannot support one without
overfitting, and the binding constraint is cost, not model capacity.

---

## 4. Verification (commands actually run)

```bash
/usr/bin/python3 tools/fetch_binance_4h_history.py --start 2020-01 --end 2021-11
#   -> 10 symbols, 2020-01-01/2020-08/2020-09 .. 2026-11-22, 13.5k-15.1k bars

/usr/bin/python3 -m py_compile ml_direction_honest/{run,evaluate,vol_sizing}.py   # COMPILE_OK

/usr/bin/python3 ml_direction_honest/run.py --data-dir data/cache/binance_4h_ext  # exit 0, 10/10 symbols
/usr/bin/python3 ml_direction_honest/vol_sizing.py                                # exit 0, 10/10 symbols
```

Artifacts: `direction_honest_20261130T102824Z.json` and `vol_sizing_20261130T103527Z.json`
(plus `latest.{json,md}` for each).

### Direction result (symmetric, extended history, 26–40 bp round trip)

| symbol | acc | majority acc | predicted-UP | net bp/trade | t | hit | long n/bps | short n/bps | bear bps |
|---|---|---|---|---|---|---|---|---|---|
| BTCUSDT | 0.818 | 0.820 | 0.003 | −23.3 | −3.92 | 0.430 | 4 / −120.0 | 2048 / −23.1 | +2.6 |
| ETHUSDT | 0.803 | 0.831 | 0.080 | −10.9 | −1.36 | 0.452 | 172 / +15.9 | 1880 / −13.3 | +5.2 |
| BNBUSDT | 0.833 | 0.833 | 0.000 | −27.6 | −4.19 | 0.429 | 0 / — | 2052 / −27.6 | −9.5 |
| SOLUSDT | 0.824 | 0.829 | 0.008 | −23.6 | −2.04 | 0.473 | 15 / −60.7 | 1861 / −23.3 | +45.0 |
| XRPUSDT | 0.801 | 0.816 | 0.027 | −32.3 | −3.56 | 0.455 | 49 / −74.4 | 2003 / −31.3 | −9.2 |
| ADAUSDT | 0.833 | 0.836 | 0.004 | −23.2 | −2.30 | 0.465 | 14 / −49.6 | 2038 / −23.0 | +6.4 |
| DOGEUSDT | 0.827 | 0.827 | 0.000 | −31.7 | −3.00 | 0.453 | 0 / — | 2052 / −31.7 | −14.7 |
| DOTUSDT | 0.816 | 0.853 | 0.046 | −29.0 | −2.92 | 0.464 | 91 / −141.6 | 1777 / −23.2 | −40.2 |
| AVAXUSDT | 0.817 | 0.822 | 0.009 | −26.8 | −2.31 | 0.459 | 20 / −189.3 | 1820 / −25.0 | +23.5 |
| LINKUSDT | 0.798 | 0.830 | 0.061 | −29.8 | −2.97 | 0.460 | 118 / −27.1 | 1934 / −29.9 | −11.2 |

- **c1–c7 false on every symbol; c8 (leakage) true.** Verdict remains `HONEST_NULL`.
- Accuracy is *below* the majority-class rate on all 10 symbols (lift −0.002 … −0.035).
- Bear fold positive on 5/10 (+2.6 to +45.0 bps), negative on 5/10 — a null, not a regime edge.

### Volatility sizing result

Pooled OOS 128,648 rows: R² **0.311**, Spearman IC **0.621**, MAE **159.8** vs constant 186.8 and
trailing-20 174.4. Realized vol by predicted quintile: 194 → 285 → 350 → 422 → 644 bps (monotone).
Vol-targeting cuts pooled annualized vol 91.9% → 71.9%, vol-of-vol 42.3 → 16.9 (−60%), max DD
−88.5% → −84.2%. Per symbol DD improves on 6/10 (BTC −77→−65%, ETH −81→−71%, BNB −72→−63%,
SOL −97→−86%) and worsens slightly on 4.

**This is not an edge.** It is a risk model: direction stays unpredictable, and a position sizer with
zero expected return cannot create one. It is useful for sizing stop distance and exposure.

---

## 5. Where the work lives (GitHub / DB)

- **Git:** branch `ml/honest-4h-symmetric-vol-sizing-20261130` (cut from `fix/litellm-free-first-20261127`), single commit, 35 files; path `ml_direction_honest/` plus
  `tools/fetch_binance_4h_history.py`, this doc and
  `research/backlog_200_by_asset_class_2026-11-30.md`. Before this session `ml_direction_honest/` was
  **untracked** — it existed only in the working tree. It is committed locally now; **not pushed**.
- **Data:** `data/cache/binance_4h_ext/` is gitignored (15 MB of CSVs). Reproducible via
  `tools/fetch_binance_4h_history.py`, which is committed.
- **MySQL:** **nothing is written to `ejaguiar1_stocks` or `ejaguiar1_backtests`.** There is no
  `pymysql` / `to_sql` call anywhere in `ml_direction_honest/`, and no other module imports it.
  Its only outputs are JSON/MD artifacts.

### Should we write these to `ejaguiar1_stocks`?

**No — not as picks.** The audit pipeline's tables (`at_raw_picks`, etc.) drive TP/SL resolution and
the live dashboards; inserting a strategy that is negative on 10/10 symbols would create work for the
resolver and pollute the win-rate, which is the number we are trying to keep honest.

**Yes — as research records**, into `ejaguiar1_backtests` (the research DB), if a provenance trail is
wanted. Suggested row shape: `strategy_key='ml_direction_honest_4h_sym'`, timeframe `4h`,
`verdict='HONEST_NULL'`, `n_trials=120`, per-fold net bps, artifact filename, git sha. Never in
`ejaguiar1_stocks`, never as pending picks, never with a non-null TP/SL (there is no fill to resolve).

The vol-sizing model is the one thing that could legitimately reach production, but as a **sizing
overlay** in `alpha_engine` — scaling existing picks' size by predicted vol — not as its own signal.

---

## 6. External review notes (`mlalt/`, arena.ai session)

The peer's Windows paths (`C:\Users\zerou\Downloads\workspace-01a22b7b-…\mlalt`,
`ml_alt_edge_report.md`, `ml_alt_report_chart.png`) are **not reachable from this machine** — no
`/mnt/c` mount and no copies in the repo — and the arena.ai link requires their session. The summary
pasted in chat is all I can evaluate. It is consistent with our numbers:

- their 0/60 configs and best DSR 0.05 match our c2–c7 failing everywhere;
- their base rates (always-long 52.0% at 1d, 54.4% at 3d, 51.0% at 5d) match our daily always-up
  result (+2.47 bp/day net, turnover 0.002);
- their one Bonferroni survivor (`xast_eth_ret_6`, IC −0.082) dying out of regime matches our
  regime-instability finding;
- their funding carry (11.6%/yr gross, decaying 30.6% → 2.6%) is the only structurally positive thing
  in either body of work, and they flag it as gross — we agree, and it should be netted before anyone
  quotes it.

One correction to their framing: they call `+20bp/day` planted edge "undetectable" (t 1.84). That is
a *power* statement about their sample, not about the market; our 4h sample has ~20k blocks, where a
20 bp/day edge would be detectable. Our harness fails C5 on realized data, so the conclusion holds
anyway.
