# Methodology — how this programme tests a prediction, and what has survived

**Date:** 2026-11-30 · **Owner:** freebuff-deepseek-v4-1-flash-fast
**Purpose:** one document from which a competent quant could rebuild every harness, re-run every
verdict, and see exactly which claims are load-bearing. Companion to
`research/ML_NEXT_TESTS_2026-11-30.md` (verdict log), `research/INDEX_2026-11-29.md` (artefact
index) and `research/trial_ledger.local_summary.json` (multiple-testing ledger).

---

## 0. The one-paragraph answer

Across **569 logged trials and 50 sealed phase-2 tests, nothing has produced a deployable
directional edge.** Price direction is not predictable at any horizon tested (1 h, 4 h, 1 d, 5 d,
21 d) in any of the six asset classes; median AUC is 0.50 and every long-only "hit rate" collapses
once compared with its own base rate. What *is* real, and survives calibration, out-of-sample splits
and deflation, is **volatility and risk**: the direction of realised vol (AUC 0.62–0.80 per asset,
pooled-calibrated to within 0.019), the variance risk premium as a *statistical* fact (0.83 hit
rate), and the use of both as a **sizing overlay** (ΔSharpe +0.379, 95 % CI [+0.060, +0.938],
placebo p = 0.002). The honest deliverable is defensive, not directional.

---

## 1. Non-negotiables (every test obeys these)

| Rule | Implementation |
|---|---|
| **M-107: seal before you look** | a prereg file with definitions, split, gate and falsifier is written and committed *before* the first return is read. Files: `research/prereg_*.md`, `research/phase2_prereg_2026-11-29.md`. |
| **No look-ahead** | features strictly pre-`t`; a **purge** of ≥ 1 bar between train label end and test start; a truncated-series guard that rebuilds features on data ending before the final bar and asserts the last common row is byte-identical. |
| **Never benchmark against zero** | every directional claim is compared to its **base rate** (share of up-days / up-months) and to equal-weight or buy-and-hold. This is the single most common error the protocol exists to stop. |
| **Costs are charged** | 4 bp round trip crypto, 2 bp equity/FX/commodity. Options get a separate schedule (§5.4). Gross and net are always reported separately. |
| **Inference gate** | OOS t ≥ 2 **and** in-sample sign consistency at ≥ 50 % magnitude, on non-overlapping samples or with Newey–West/block-bootstrap errors. Trial-level significance is not accepted alone — a signal that passes at trade level and fails at day level is auto-refuted (`tools/research/daylevel.py`). |
| **Deflation** | any Sharpe claim carries a Deflated Sharpe Ratio (Bailey–López de Prado) with an explicit `n_trials`; the standing bar is DSR ≥ 0.95. |
| **Documentation** | every code fix gets `updates/YYYY-MM-DD-*.md`; every research verdict gets a JSON artefact plus a line in the verdict log. |
| **Never push** | local commits only, ownership declared by path in `tools/agent_ownership.json`. |

---

## 2. Data inventory (all caches gitignored, reproducible by script)

| Path | Contents | Used by |
|---|---|---|
| `data/cache/binance_1d/`, `binance_4h/`, `binance_4h_ext/` | crypto OHLCV, 1 000+ daily / 4 h bars | everything crypto |
| `data/cache/binance_flow/` | taker buy/sell volume, trade counts | IT-28 flow tests |
| `data/cache/asset_class_review/` | 220 clean daily series (49 stocks, 20 ETFs, 17 FX, 7 commodities) + `_quarantine/` (24 corrupt) | predictability matrix, cross-sectional tests |
| `data/cache/intraday/` | 49 hourly files | 1 h horizon tests |
| `data/cache/funding/`, `futures/`, `futures_roll/` | perp funding, quarterlies, 40 per-contract series | IT-23, T185 |
| `data/cache/fundamentals*/` | SEC EDGAR PIT (49 tickers): shares, GP/A, quarterly | T183/T189/T195 value-quality |
| `data/cache/stock_long/`, `stock_unadj/` | split-adjusted and unadjusted prices + splits | PIT tests, adjustment-consistency checks |
| `data/cache/pm/` | 285 prediction-market price histories | prediction-market signals |
| `data/cache/vol/` | `^VIX ^VIX3M ^VIX9D ^GSPC SPY SPY_TR SVXY VIXY VIXM UVXY VXX ^VXN QQQ ^IRX CAOS JEPI` | VRP work (this session) |
| `data/cache/events/` | macro events, CNN fear&greed, CBOE put/call | conditioning |

Provenance notes that matter: **Yahoo stamps daily bars at 14:30 UTC** — a naive append duplicates
every day and lets a forecast resolve on its own entry bar (bug found and fixed 2026-11-30).
**bookDepth history is 89 days per symbol and ends 2026-11-29**, so any depth-conditioned test has
~24 OOS days, not the 89 the file count suggests.

---

## 3. The four harnesses

### 3.1 Walk-forward classifier harness (the 512-cell matrix)
`tools/research/predictability_matrix.py`.
- Expanding window, 3 folds minimum, 60/40 initial split, **purge = 1 bar**.
- Model: HistGradientBoosting (300 iters, lr 0.05, depth 4, leaf 20, L2 1.0, seed 0) — chosen because
  it needs no scaling and handles NaNs; nothing exotic, deliberately.
- Target: `sign(next-period return)` and, separately, `|next return| ≥ 2/3 quantile of *train* |return|`
  (the big-move target).
- Every cell reports **AUC, accuracy, base rate, and a shuffled-label null**. A cell passes only if
  AUC > 0.55, accuracy > base rate, null p < 0.05, and it survives Bonferroni across cells.
- Two known harness bugs were found and fixed (2026-11-30): a classifier-suffix bug that silently
  dropped FX and commodities from the matrix, and a zero-volume bug. Both are documented in
  `updates/2026-11-30-forced-flow-orderbook.md`. **Any number from before that fix is invalid for FX
  and commodity** — this is why IT-27 was re-run.

### 3.2 Event-study / day-level replay
`tools/research/daylevel.py`.
- Freezes one estimator for all event-style signals: **block bootstrap over days, block = 8**.
- Purpose: kill signals that only exist because 20 correlated trades happen on the same day. The
  cascade family passed at trade level and died here (IT-30).
- Sign-consistency rule now enforced in code: IS and OOS must share sign at ≥ 50 % magnitude.

### 3.3 Portfolio overlay harness (the only forward, non-backtested evidence)
`paper_trading/vol_sizing.py` → `paper_trading/portfolio_manager.py`, evaluated by
`tools/research/paper_vol_target.py`.
- 430 real forward trades, 164 days, **91.6 % price coverage** after the cache backfill.
- Statistics: **block bootstrap** for the ΔSharpe CI, and a **shuffle placebo** (randomly permute the
  size multipliers while holding the trade sequence fixed) — if a random sizing gets the same ΔSharpe,
  the signal is doing nothing.
- Result: ΔSharpe **+0.213 → +0.379** after coverage went 56 % → 91.6 %, CI **[+0.060, +0.938]**,
  placebo **p = 0.002**. MDD flat (−0.47 → −0.45 %), which is *structural*: in a book where every bet
  is bounded by its own stop, position sizing cannot fix drawdown.

### 3.4 Premium / statistical harness
`tools/research/certainty_scan.py`, `tools/research/vrp_forward.py`.
For premia you do not fit anything — you count, and then you check the count is not an artefact of
where you started counting:
- **non-overlapping sampling at the horizon**, and **all 21 phases averaged** (a single phase moved
  the reported band hit rate from 0.779 to 0.892 — this is now mandatory).
- IS/OOS split with the split date sealed in advance.
- Costs as a **schedule** with a sensitivity across 0×/1×/2×/4× and a break-even multiple.
- Deflated Sharpe with `n_trials` = the number of candidates actually run.

---

## 4. What was tried and eliminated

Grouped by family. "Refuted" means it failed the §1 gate on this data; most are also economically
unlikely, which is why they are on the do-not-retry list.

### 4.1 Directional price prediction — **dead, everywhere**
| Family | Examples | Verdict |
|---|---|---|
| Daily direction, ML | H-265, 512-cell matrix | AUC ≈ 0.50, all strategies < buy-and-hold |
| Intraday direction (1 h / 4 h) | T250, T251, T251b | refuted |
| Short-term reversal | H-269 | AUC 0.487–0.498 |
| Cross-sectional momentum 12-1 | H-267 | Sharpe 0.036, 6/13 years positive |
| Time-series momentum 12-1 at 21 d | certainty scan, 96 assets | median hit 0.536 vs **base 0.572** → **negative edge** |
| Candlestick / recency features | H-268 | uplift −0.007 |
| Post-earnings drift | H-270 | untested — Yahoo earnings API unavailable (data gap) |
| FX & commodity matrix | IT-27 (85 cells re-run) | 0 passes, mean AUC 0.50 |

### 4.2 Flow, microstructure and forced selling
| Family | Verdict | Deciding number |
|---|---|---|
| Funding extremes | refuted | — |
| Funding × OI carry (IT-23) | refuted | OOS +59.9 bp but NW t **0.99**; IS −36.2 bp → sign flip |
| Forced-flow / liquidation cascades | refuted | day-level replay kills it |
| Vol-conditioned cascade (IT-24) | refuted | 0/6 symbols at day-level t ≥ 2 |
| Order-book imbalance ±1 % (IT-25) | **not tradeable** | IC +0.037…+0.064 (p<0.001) but decays with distance; best net **+2.6 bp** |
| OBI × book thickness (IT-28) | refuted 6/6 | thick arm needed a 5-day local rank to be identifiable at all (n=171–246); best \|t\| = **1.72**; two earlier "hints" (SOL +26.9, DOGE +35.5 bp) reversed to −4.0 and −13.5 |

### 4.3 Cross-sectional premia
| Family | Verdict |
|---|---|
| Low-vol / low-beta (IT-26) | **refuted as a return premium** (OOS −2.51 bp/d stocks, −2.50 ETFs, t −2.43) but **real as risk**: Sharpe 1.17 vs 1.01, MDD −13.0 % vs −22.3 % |
| Value / quality on PIT fundamentals (T183–T195) | refuted — book-to-price, earnings yield, GP/A, quality ROE all fail; several earlier "passes" were split- or adjustment-basis artefacts |
| Futures roll yield (T185) | refuted, −89.5 bp, t −2.21 |

### 4.4 Premium harvesting
| Family | Verdict |
|---|---|
| Variance risk premium, ETF vehicles (C1–C4) | **refuted**: best OOS Sharpe 0.57 vs SPY 0.76, MDD −62 % to −89 %, DSR 0.00 |
| VRP, defined-risk put spread at modelled prices (C5) | CANDIDATE — Sharpe 1.31 but DSR 0.82 and MDD −70.8 % |
| VRP, put spread at **live-chain prices** (C5c) | **refuted**: Sharpe **0.56**, t 1.38, DSR 0.34 |
| VIX fear-long / T147, CBOE replication T141 | fail both windows |

---

## 5. Best available approach, per asset class

Read this as "what I would actually put capital behind", not "what scored best in a backtest".

### 5.1 US equity index & large-cap equity (SPY, QQQ, IWM, DIA, VTI, VOO)
- **Best: volatility/big-move forecasting + vol-target sizing.** Big-move classifier AUC: VTI 0.771,
  SPY 0.762, QQQ 0.748, DIA 0.739, VOO 0.709, IWM 0.689 (pooled OOF, 47 498 rows). Pooled calibration
  max deviation **0.019**, slope 0.997, top-decile lift **1.98×**.
- Sizing overlay: SPY Sharpe +0.49 → +0.60, MDD −59.6 → −50.8 %; QQQ +0.74 → +0.88, −57.4 → −41.8 %.
- **Do not** trade direction on these; **do not** sell index vol via ETFs.

### 5.2 Rates, credit and bond ETFs (TLT, IEF, HYG, LQD)
- **Best: big-move probability only.** HYG AUC **0.800** (the highest single cell in the programme),
  IEF 0.696, TLT 0.670, LQD 0.654 — because rate moves are vol-clustered, exactly like equity.
- Top-decile precision lift 1.57–2.54 with n ≥ 195. LQD failed the deployable (causal) lift bar at
  1.38× → treat as rank-only.
- The MOVE index does **not** carry a variance premium (55.0 % hit) — rates vol is not systematically
  overpriced. Do not run a short-MOVE book.

### 5.3 Commodities (GLD, USO, DBC, XLE, plus GC/CL/HG/NG/SI/ZC/ZS futures)
- **Best: GLD/XLE volatility models** (AUC 0.643 / 0.693). Direction: refuted (IT-27, AUC 0.50).
- Vol-premium exists in gold (GVZ 75.1 %) and oil (OVX 71.2 %), but the same smile problem applies and
  commodity option liquidity is worse than SPX — **research only**.

### 5.4 Crypto (BTC, ETH, SOL, BNB, XRP, DOGE)
- **Best: nothing directional.** Funding, cascades, cross-sectional 4 h, OBI ±1 %, funding×OI all
  refuted. The only positive IC (order-book imbalance, +0.037…+0.064) does not survive costs
  (best net +2.6 bp).
- **Vol-target sizing is the one real result**: cuts crypto MDD materially; adds no return.
- Depth-conditioned flow is **not identifiable** on 89 days — needs ≥ 6 months before retesting (IT-35).

### 5.5 FX (17 pairs, EURUSD, GBPUSD, USDJPY, …)
- **Best: nothing.** 50 cells, mean AUC 0.50, 0 passes, no gate survivor. EURUSD vol-direction AUC
  0.536 is the only flicker and it is below any usable bar.

### 5.6 Prediction markets (Polymarket/Kalshi)
- Signals exist in the pipeline (`alpha_engine/polymarket_signals.py`, `kalshi_signals.py`) but no
  sealed test has cleared the §1 gate; treat as unvalidated.

---

## 6. Top 5, overall (ranked by evidence quality, not by backtest return)

| # | What | Numbers | How it is used | Reproduce |
|---|---|---|---|---|
| **1** | **Volatility / big-move probability model** | AUC 0.62–0.80 per asset; pooled calib. max dev **0.019**, slope 0.997; top-decile lift **1.98×**; Brier 0.1903 → 0.1893 | gate/size everything else; never as a direction call | `tools/ml_vol_forecast.py`; `research/VOL_CERTAINTY_CALIBRATED_2026-11-30.md` |
| **2** | **Causal vol-target sizing overlay** | 430 forward trades, coverage 91.6 %: ΔSharpe **+0.379**, CI **[+0.060, +0.938]**, placebo **p = 0.002**; MDD flat by construction | live in `paper_trading/vol_sizing.py`, `PAPER_VOL_TARGET=0` kills it | `tools/research/paper_vol_target.py` |
| **3** | **Low-vol / low-beta defensive equity sleeve** | Sharpe **1.17 vs 1.01**, MDD **−13.0 % vs −22.3 %**; cost: −2.5 bp/day of return | defensive allocation only — it is a risk trade, not an alpha trade | `research/ML_NEXT_TESTS_2026-11-30.md` IT-26 |
| **4** | **VRP as a no-trade veto + ≤10 % hedged sleeve** | hit **0.833** phase-averaged (0.812 IS → 0.829 OOS); median premium **+4.25** vol pts; chain-priced spread Sharpe **0.56** → not standalone | veto selling vol when trailing VRP < 0 (true today); sleeve at ≤10 % → 2.6 % ann, −10.5 % MDD | `tools/research/vrp_forward.py` |
| **5** | **Rates/credit big-move cell (HYG → LQD → IEF → TLT)** | AUC **0.800 / 0.654 / 0.696 / 0.670**, lift 1.57–2.54, n ≥ 195 | strongest single signal-to-noise cell found; use for event-risk sizing in a bond sleeve | `research/VOL_CERTAINTY_CALIBRATED_2026-11-30.md` §4 |

Symbol-specific mentions worth keeping: **HYG** (AUC 0.800) is the best predictor measured anywhere in
this repo; **VTI/SPY** (0.771/0.762) are the best liquid large-cap cells; **QQQ** gives the largest
overlay improvement (Sharpe +0.14, MDD −15.6 pp); **LQD** is rank-only (lift 1.38 < 1.5).

---

## 7. What would overturn these verdicts

1. **A historical options chain** (OptionMetrics/ORATS/CBOE EOD). Everything about the VRP verdict
   above rests on a single-day smile; with 2007–2026 real wings, C5 could pass or fail properly
   instead of being extrapolated from a ×0.74 credit calibration.
2. **≥ 6 months of bookDepth history**, which would make IT-28/IT-35 identifiable rather than
   underpowered at ~24 OOS days.
3. **A live-veto extract with actual forward records** (T161 was UNDERPOWERED because the shared MySQL
   would not serve a bulk extract).
4. **Longer forward-ledger history.** The Brier scoreboard currently has 11 forecasts and 4 resolved;
   the n=30 verdict gate is unreachable without logging new rows (IT-34).

---

## 8. Reproduction quickstart

```bash
source .venv/bin/activate                 # pandas 3.1.1, numpy 2.4.6, yfinance 1.8.0

# 1. volatility signal + calibration
python3 tools/ml_vol_forecast.py
# 2. sizing overlay on the forward ledger
python3 tools/research/paper_vol_target.py
# 3. the VRP forward test (writes JSON + prospective ledger)
python3 tools/research/vrp_forward.py
# 4. predictability matrix (crypto / equity / FX / commodity)
python3 tools/research/predictability_matrix.py
# 5. day-level replay of any event signal
python3 tools/research/daylevel.py --help
# 6. refresh the forecast ledger + publish the Brier scoreboard
./tools/research/refresh_forecast_ledger.sh
```

Every script prints its own coverage, sample sizes, cost schedule and as-of dates; nothing silently
substitutes a default. If a data file is missing the script reports it rather than degrading to a
different universe — that failure mode (silent ticker fallback) is itself a documented fixed bug
(`updates/2026-11-29-enhanced-strategies-import-fallback.md`).

---

## 9. Provenance

Every number above traces to a committed artefact:

| Claim | Artefact |
|---|---|
| 569 trials, 0 kept; Bonferroni 3.92 at α=0.05 | `research/trial_ledger.local_summary.json` |
| 50 sealed phase-2 tests, 0 deployable edges | `research/phase2_summary_2026-11-29.md` |
| 512-cell matrix, FX/commodity fix | `research/PREDICTABILITY_MATRIX_*.json`, `updates/2026-11-30-forced-flow-orderbook.md` |
| Vol AUC + calibration table | `research/VOL_CERTAINTY_CALIBRATED_2026-11-30.md` |
| ΔSharpe +0.379, placebo p=0.002 | `updates/2026-11-30-paper-book-vol-target-sizing.md` |
| IT-23/24/26/28/30 verdicts | `research/ML_NEXT_TESTS_2026-11-30.md` |
| VRP hit rates + forward test | `research/VRP_FORWARD_2026-11-30.json`, `research/VRP_FORWARD_2026-11-30.md` |

Where a number in this document and its artefact disagree, **the artefact wins** — this file is a
synthesis and synthesis is where rounding turns into overclaiming.
