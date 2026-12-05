# Strategy Hub: n=0 / BLOCKED_ON_DATA mitigation + proven-edge hunt (2026-12-04)

**What was broken**
- 107 of 153 strategies were `OBSERVE` with n=0, and 17 were `BLOCKED_ON_DATA` with the
  vague reason "option-chain/intraday (missing)". None of them had ever produced a trade.

**What changed**
1. `tools/registry_measure.py` (new) implements the 44 registry rules that only need daily
   OHLC and replays them on the cached panel (`data/cache/hub_scan/`). Proxies are named in
   each rule's note (e.g. EQ-05 uses QQQ/SPY instead of SPDR sectors). 68 rules that truly
   need a missing feed are written to `blocked` with the exact missing feed - never faked.
2. `tools/unblock_rules.py` (new) measures 7 previously-blocked rules on free public feeds:
   Binance funding prints + 8h klines (CR-01, CR-08), and FRED yield curve
   (BD-02, BD-04, BD-08, BD-10, CM-04). Fed at `data/cache/fred/`, `data/cache/funding/`.
3. `tools/futures_rule_backtest.py` fixed (lowercase column names) + real futures ledgers
   generated for CL/GC/HG/NG.
4. `tools/etf_momentum_sweep.py` + `tools/etf_momentum_validate.py` (new): 63-variant sweep
   of ETF momentum, then a four-part validation (split-half, walk-forward, vs-SPY excess,
   deflated t).
5. Full ETF history fetched via yfinance (SPY back to 1993, TLT/IEF/SHY/LQD to 2002,
   HYG to 2007, GLD to 2004, VIX/VIX3M/VXX/SPX).

**Result on the hub**
- n=0 rows: 107 -> 63 (all remaining ones are the blocked-by-feed set or gates).
- ACCUMULATING: 18 -> 53; CANDIDATE: 2 -> 6; ELIMINATED: 7 -> 17; FORWARD: 2.
- Pooled class t-stats (LEDGER evidence only): ETF t=8.35, EQUITY t=4.41,
  COMMODITY t=1.79, CRYPTO t=1.02, FUTURES t=1.05, FOREX t=0.58, BOND t=-0.73,
  OPTIONS t=-2.02 (VXX long-vol is a loser), MEMECOIN t=0.31.

**The proven edge (honest version)**
The best variant - top-3 11-month momentum, monthly rebalance, 42-day hold - looked
spectacular in-sample (n=138, mean +3.33%, t=5.69, PF 3.49). Validation says:

| check | result |
|---|---|
| split-half | t=5.62 then t=3.05 (both positive) |
| walk-forward (2y train / 1y test) | n=96, mean +3.25%, t=4.93 |
| excess vs SPY buy-and-hold | +0.14%, **t=0.29** - no alpha |
| deflated t (63 variants) | 2.81 |
| risk-adjusted, 1994-2026 | Sharpe 0.68, maxDD **-23.5%** vs SPY 0.46 / **-56.5%** |

Verdict: **DRAWDOWN_MITIGATION**, not alpha. The edge is risk management: half the max
drawdown of SPY with a higher Sharpe. It is NOT a rare alpha edge and must not be
registered as one. Anything claiming otherwise on this page would be the overfitting
artifact the protocol exists to catch.

**Other candidates (BACKTEST tier, unvalidated)**
- ET-02 sector momentum: n=138, t=3.50, PF 2.48 (this is the same family as ETF-SWEEP-1)
- FU-06 trend_vol_filter: n=527, t=3.02, PF 1.46
- HERMES-02 forex zscore fade: n=86, t=2.74, PF 3.71
- S1-MIMO (EQUITY, FORWARD): n=246, t=3.82, PF 2.15 - the strongest non-ETF row
- E1-MIMO (ETF, FORWARD): n=169, t=3.80, PF 2.17

**Known dead ends (kept visible)**
- FU-05 gap_fill: n=1000, mean -0.065% -> ELIMINATED
- BD-05 flight-to-quality on TLT: n=11, t=-3.10 -> ELIMINATED
- BD-01 duration momentum: n=44, t=-5.23 -> ELIMINATED
- OP-07 VIX backwardation -> VXX: n=26, mean -6.05%, t=-2.02 -> ELIMINATED
- HERMES crypto rules (5-7): all eliminated

**Next**
- Run the same validation gauntlet on S1-MIMO / E1-MIMO / FU-06 before any roster promotion.
- /ask-ring261T: attempted, but Ring 2.6 1T is no longer available as a free OpenRouter
  model (HTTP 404 "transitioned to a paid model"). Fell back to Gemini 2.5 Flash via
  GEMINI_API_KEY for the data-unblock consultation; its top picks (variance premium,
  funding-rate extremes, EIA inventory drift, PEAD, curve steepening) guided the FRED +
  Binance integration above.

PAPER ONLY. No orders, no capital, not investment advice.
