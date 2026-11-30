# Cross-sectional crypto/equity + one LLM-sourced hypothesis — iteration results, 2026-11-30

Follow-on to `PREDICTABILITY_MATRIX_2026-11-30.md`. Everything below is net of stated costs,
60/40 chronological with a purged boundary, and reports **gross next to net** so a cost-driven
negative can never be misread as a reversed signal.

## 1. Crypto, 4h bars, cross-sectional (20 USDT pairs, 2024-02 → 2026-11)

Book: rank symbols by trailing return, long top third / short bottom third, hold 16h, rebalance
every 16h (non-overlapping), 20 bp round trip.

| lookback | IS net bp | OOS net bp | OOS t | gross (all) |
|---|---:|---:|---:|---:|
| 3 bars (12h) | −24.5 | −13.7 | −3.9 | ≈ +0.2 |
| 18 bars (3d) | −29.2 | −16.3 | −4.8 | ≈ +0.4 |
| 72 bars (9d) | −19.1 | −16.8 | −5.3 | ≈ +1.8 |

The negative t-stats are **entirely cost**: gross long-short is within ±2 bp of zero while the
round trip is 20 bp. Same conclusion at every lookback.

A pooled cross-symbol model (one HistGB trained on all symbols with cross-sectional rank features,
predicting forward return minus the cross-sectional mean) reached **pooled OOS AUC 0.534**
(folds 0.550 / 0.515 / 0.540) — a real if small ranking signal — yet its costed book nets
**−18.8 bp/rebalance (t −5.3)**, i.e. gross ≈ +1.2 bp against a 20 bp cost. Ranking skill that is
smaller than the spread it must cross is not tradeable.

## 2. Daily cross-section, long history

Panels: crypto 10 × 4,457 days (2014-09 → 2026-11), equities 49 × 16,336 days (1962 → 2026).

- **Crypto:** the only positive net cell is 21-day lookback / 5-day hold, **+63.3 bp net (t 2.52)**,
  but IS +88.6 vs OOS +28.0 (t 1.18) — the out-of-sample half is a third of the in-sample effect and
  not significant. Gross t 3.31 pooled.
- **Equities:** every long/short cell is negative, and the 1-day cells are strongly negative
  (−33 bp, t −33; hit rate 36%). Gross for the 5-day-lookback/1-day-hold cell is **−9.3 bp (t −9.3)**,
  i.e. a genuine short-term reversal: recent winners underperform. It is smaller than the 24 bp pair
  cost.
- **The reversal's long-only form is the trap this harness exists for:** buying the bottom third and
  holding 21 days shows **+111 bp net (t 4.20), +120.7 OOS (t 3.24)** — and **−6.6 bp vs the
  equal-weight universe (t −1.66)**. It is beta: the panel is 49 survivors that went up. Reported net
  alone, that line would have looked like the first working strategy of the day.

## 3. LLM-sourced hypothesis: funding extremes → liquidation reversion

Asked a free model (openrouter/free via g4f.dev) for three mechanism-grounded hypotheses using only
this data. Tested the cheapest: extreme 8h funding (trailing 0.5%/99.5% over 500 settlements) plus
top-decile 20-day realised vol, trade the opposite way, exit at the next settlement (8h), 10 bp.

| | n | gross bp | t |
|---|---:|---:|---:|
| all | 1,952 | +11.2 | 1.50 |
| in-sample | 1,170 | **+35.4** | **3.61** |
| out-of-sample | 781 | **−25.4** | **−2.23** |

**REFUTED.** The in-sample half looks like a finding and the out-of-sample half is significantly
wrong-signed; net OOS is −35.4 bp (t −3.11). A sign flip across halves is the strongest possible
argument against promoting it.

## 4. Where this leaves the "make an ML that works" goal

- Directional prediction at 1h–7d is **not demonstrated** for any series tested: 512 matrix cells,
  24 cross-sectional cells, one funding cell — and the only cell that ever cleared a gate
  (ETH 4h/16h, AUC 0.566, permutation p=0.01) dies on a 512-trial Bonferroni correction and earns
  +16.5 bp/trade at t = 1.10.
- The one prediction problem in this repo with **measured, out-of-sample skill is magnitude, not
  direction**: the volatility model (`ml_direction_honest/vol_sizing.py`) reaches R² 0.311, IC 0.621,
  MAE 159.8 vs 186.8 constant, monotone quintiles (194 → 644 bp) and cuts max drawdown from −88.5% to
  −84.2% when used as a sizing overlay. That is a working predictor of *how much*, and it is wired as
  an overlay (`alpha_engine/vol_target_overlay.py`), not as a signal.
- Everything is now forwarded, not re-tuned: `research/live_forecasts_2026-11-30.jsonl` holds 11
  labelled forecasts and `tools/research/monitor_forecasts.py` scores them hourly.

## 5. What would change the verdict

1. A data source that is not OHLCV: order-book imbalance, liquidation prints, or exchange netflow at
   the same 4h horizon.
2. Funding extremes tested with a *wallet-level* crowd measure rather than a price-return proxy, and
   at longer holds (they currently mean-revert within one settlement).
3. The ETH 16h candidate accumulating ~300 resolved forward trades at ≥+16 bp/trade.

Not one of these is a promise; they are the only directions this evidence leaves open.

## Provenance

- `tools/research/crypto_cross_sectional.py` → `CRYPTO_CROSS_SECTIONAL_2026-11-30.json`
- `tools/research/cross_sectional_daily.py` → `CROSS_SECTIONAL_DAILY_2026-11-30.json`
- `tools/research/funding_extreme_reversion.py` → `FUNDING_EXTREME_REVERSION_2026-11-30.json`
- LLM consult: g4f.dev `openrouter/free`, one call, answer recorded above; the hypothesis is the
  model's, the test and the refutation are mine.
