# ML per-asset-class programme — IT-23…IT-30 results + risk-adjusted layer (2026-11-30)

Owner: `freebuff-deepseek-v4-1-flash-fast`
Protocol: `research/prereg_it23_30_2026-11-30.md` (sealed 13:25Z, before any of these returns
were computed). Commits are local only; nothing pushed.

## What was broken before this session's tests

**The order-book imbalance sign was inverted.** Binance's data dictionary and the
`binance-public-data` maintainers both state that in the `bookDepth` archive a **negative
`percentage` is the bid side** (below mid). `tools/research/orderbook_imbalance.py` computed
`notional[+1 %] − notional[−1 %]`, i.e. **ask − bid**. Every OBI number in
`research/ORDERBOOK_IMBALANCE_2026-11-30.json` therefore has the wrong sign: the reported
IC of −0.031…−0.060 is a **positive** +0.03…+0.06 effect, and the reported "accuracy below base"
(0.476–0.491) is actually **above** base (0.51–0.53 vs base 0.47–0.49). Fixed in
`tools/research/obi_deep_buckets.py`.

**A second data defect was audited, not assumed.** `binance-public-data` issue #496 reports the
inner ask bands (+0.2 %, +1 %, +2 %) froze from 2026-09-03. The new `bookdepth_qc.py` counts
distinct values per band per day: BTC 85/89 days fully clean, ETH 82/89; the +1 % ask band is the
only materially affected one (4 frozen days BTC, 7 ETH). Those days are now excluded from every
bookDepth test.

## Results

| Test | Verdict | Number that decided it |
|---|---|---|
| IT-26 low-vol / low-beta return premium (49 stocks, 20 ETFs, 2 bp) | **REFUTED** | Stocks low-vol OOS **−2.51 bp/day** (t −1.55); ETFs **−2.50 bp/day** (t **−2.43**). Low-beta ETFs **−3.03** (t **−2.56**). High-vol/high-beta terciles were the winners (+1.05…+2.67 bp/day), i.e. the sign is opposite to the classic premium. |
| IT-23 funding × OI-sign carry (6 majors, 3-day cohorts, 4 bp) | **REFUTED** | IS −36.2 bp per trade (NW t −1.70), OOS +59.9 bp but **t +0.99** on 16 cohorts; IS→OOS sign flip. |
| IT-24 vol-conditioned cascade | **REFUTED** | sell-cascade high-vol: pooled IS **−39.1 bp**, OOS +18.4 bp; buy-cascade high-vol IS +32.7 → OOS +1.3. 0/6 symbols clear day-level OOS t ≥ 2 for either side. Conditioning on predicted vol does **not** rescue the day-clustering. |
| IT-25 OBI at ±1…±5 % with the correct sign | **NOT_TRADEABLE** | IC now **positive at every bucket**: BTC +0.038…+0.049, ETH +0.037…+0.064 (p < 0.001). It decays with distance (obi5 BTC +0.010, p 0.32) → a near-mid liquidity effect. Best net long-short: BTC +2.6 bp (obi2, 60 m), ETH −0.0 bp. Real, but under the 4 bp cost bar everywhere except one cell. |
| IT-28 taker flow × book thickness | **REFUTED / INCONCLUSIVE** | BTC unconditional OOS −5.9 bp, thin −4.7, thick arm **empty** (0.7 % of OOS rows); ETH +4.8 vs thin +4.7 vs thick empty. The thick-book arm is not identifiable in this sample — the depth level fell ~25 % in the OOS window, so the expanding 67th percentile almost never fires. |
| IT-30 day-level replay (frozen as the only accepted inference) | **REFUTED (all)** | sell-cascade 1 h: IS −7.0 bp, OOS +11.2 bp → **REFUTED_SIGN_FLIP_IS_OOS**; buy-cascade 1 h, and everything at 4 h, fails outright. The day-level rule now enforces IS sign consistency at ≥ 50 % magnitude inside `daylevel.py`, so a positive OOS alone cannot crown a pass. |
| IT-29 live forecast ledger | **PENDING 11/11** | Caches are stale (daily ends 2026-11-27, hourly ends 2026-11-29 ≈ 22:00 Z). `tools/research/score_forecasts.py` resolves any row whose horizon has elapsed and reports Brier vs the base-rate Brier; nothing has elapsed yet. |

## The risk-adjusted layer (Sharpe / max drawdown)

The user-visible question was whether any of this improves **Sharpe or MDD**, not just return.

### Vol-targeting overlay (`tools/research/vol_target_overlay.py`, causal HAR, 1 bp/turn)

Long-only, weight = min(1, expanding-median pred-vol / pred-vol), so average exposure ≈ 1.

| Series | Sample | Buy-hold Sharpe → VT Sharpe | Buy-hold MDD → VT MDD |
|---|---|---|---|
| SPY | 2000-03 → 2026-11 | +0.49 → **+0.60** | −59.6 % → **−50.8 %** |
| QQQ | 2004-12 → 2026-11 | +0.74 → **+0.88** | −57.4 % → **−41.8 %** |
| GLD | 2009-08 → 2026-11 | +0.52 → **+0.58** | −49.2 % → −47.0 % |
| TLT | 2007-10 → 2026-11 | +0.22 → +0.24 | −51.1 % → **−44.4 %** |
| BTC-USD | 2017-05 → 2026-11 | +0.55 → +0.49 | −88.6 % → **−79.5 %** |
| ETH-USD | 2019-11 → 2026-11 | +0.39 → +0.39 | −91.4 % → −88.0 % |
| SOL-USD | 2021-10 → 2026-11 | −0.16 → −0.14 | −98.6 % → −98.1 % |
| DOGE-USD | 2019-11 → 2026-11 | +0.34 → +0.22 | −99.4 % → −97.0 % |

**Read:** on equities/ETFs the overlay improves *both* Sharpe (+0.06…+0.14) and MDD
(−2.2…−15.6 pp). On crypto it cuts MDD (+0.5…+9.1 pp) but does **not** improve Sharpe — crypto's
vol forecast is real but its risk-return ratio is dominated by the level of vol, so de-risking
costs as much return as it saves.

### Low-beta / low-vol as a risk overlay rather than a return premium

Even though IT-26 fails as a return premium, the tercile legs beat the equal-weight universe on
risk-adjusted terms: STOCKS low-beta Sharpe **1.17 vs 1.01** and MDD **−13.0 % vs −22.3 %**; ETFs
low-vol Sharpe **0.87 vs 0.68**, MDD −20.3 % vs −21.0 %. So the honest statement is
"low-beta buys drawdown protection at the cost of return", not "low-beta earns excess return".

### Cross-check against the fleet

A COMS message from `copilot-cells` (H-266 FINAL) reports an independent SPY vol-forecast
AUC of **0.6155**, bootstrap CI [0.592, 0.639], with vol-targeting cutting MDD. My SPY overlay
(+0.10 Sharpe, +8.8 pp MDD) is consistent with that. Two different implementations, same
qualitative result; no claim is being made beyond "sizing works, direction does not".

## Files

- `research/prereg_it23_30_2026-11-30.md` (sealed protocol, written before any run)
- `tools/research/bookdepth_qc.py` → `research/BOOKDEPTH_QC_2026-11-30.json`
- `tools/research/lowvol_beta.py` → `research/LOWVOL_LOWBETA_2026-11-30.json`
- `tools/research/obi_deep_buckets.py` → `research/OBI_DEEP_BUCKETS_2026-11-30.json`
- `tools/research/funding_oi_carry.py` → `research/FUNDING_OI_CARRY_2026-11-30.json`
- `tools/research/vol_cascade.py` → `research/VOL_CONDITIONED_CASCADE_2026-11-30.json`
- `tools/research/taker_depth_conditional.py` → `research/TAKER_DEPTH_CONDITIONAL_2026-11-30.json`
- `tools/research/daylevel.py` → `research/DAYLEVEL_REPLAY_2026-11-30.json`
- `tools/research/score_forecasts.py` → `research/LIVE_FORECAST_SCORES_2026-11-30.json`
- `tools/research/risk_metrics.py`, `tools/research/vol_target_overlay.py` →
  `research/VOL_TARGET_OVERLAY_2026-11-30.json`

## How it was verified

Every script was run end-to-end in the project venv (python 3.13.13, pandas 3.1.1, numpy 2.4.6)
and its JSON output inspected. Three defects were found *by running*, not by reading:
the `vol_cascade` boolean-slice crash, the missing `cells` definition after a refactor, and the
overlay reporting a 40-day crypto window (excluded — the longpanel series are used instead).
`daylevel.py`'s verdict function was tightened after the first replay showed an IS-negative /
OOS-positive cell being crowned a pass.

## What is left (see `research/ML_NEXT_TESTS_2026-11-30.md`)

1. Resolve IT-29 once a full bar has closed — requires refreshing the hourly/daily caches.
2. Extend bookDepth to the other four majors so the thick-book arm of IT-28 is identifiable.
3. Wire the vol-target overlay into the paper book as a sizing rule (not a pick filter), then
   compare its paper Sharpe/MDD against the current flat-size book.
4. No direction signal in this data has survived a pre-registered gate yet: 85 FX/FUTURES cells
   at AUC 0.50, 0/6 cascade symbols at day level, and negative OBI long-short net of cost.
