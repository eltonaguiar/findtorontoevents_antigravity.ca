# Directional Trading Theory-Craft — Research Only
**Date:** 2026-12-02  
**Scope:** Stocks / Crypto / Forex  
**Status:** NO_EDGE confirmed — no picks made, no trading advice, no simulated real capital

## 1. Libraries Evaluated

### Data
| Library | Version | Status | Use |
|---------|---------|--------|-----|
| yfinance | 1.3.0 | Installed | Free price data; rate-limited; no fundamentals guarantee |

### Backtesting / TA
| Library | Status | Notes |
|---------|--------|-------|
| indicators.py (repo-native) | Present | rsi, sma, ema, atr, adx, bollinger_bands, volume_ratio |
| vectorbt | In requirements.txt | Vectorized backtester; not installed locally |
| pandas-ta | Not installed | Lightest dep, zero C compilation; recommended in repo docs |
| ta-lib | Not installed | C compilation required; Windows friction |
| backtrader | Referenced in docs | Event-driven; not installed |

## 2. Analyst / Fundamentals Sources (free tiers)
- **yfinance**: `.recommendations`, `.earnings`, `.income_stmt`, `.balance_sheet` — free but rate-limited
- **SEC EDGAR**: Free, authoritative; requires XBRL/10-K/10-Q parsing
- **Finnhub / Alpha Vantage / Polygon**: Free tiers with rate limits; analyst ratings, earnings estimates
- **openbb[yfinance,fred,fmp]**: Aggregator referenced in repo docs

## 3. Cost Structure (per side)

| Class | Cost | Break-even win rate |
|-------|------|---------------------|
| Stocks | 5–12 bp | ~53–56% |
| Crypto | 4–8 bp | ~51–54% |
| FX | 2 bp | ~50.3–50.9% |

## 4. Why Directional Approaches Fail (Proven)

| Test | Result |
|------|--------|
| M-108 gates | 0/26 candidates passed (naive baseline, ΔIC>0.01, after-cost Sharpe>1, block-permutation p<0.05, BH-FDR q<0.05) |
| Live stock model v3 | Backtest AUC .5124, net −3.72 bp → NOT PROMOTED |
| Forward cohort (53/60 resolved) | 60.4% hit, +8.34 bp, t=.32, DSR=.417 → NOT PROMOTED |
| Cross-sectional rankers | Long-short: −22% stocks, −99.9% crypto, −37% FX |
| 5-day absolute models | AUC 0.494–0.506, underperformance vs buy-and-hold |
| Stocks 20-day HGB | AUC 0.503, paired p=0.60 vs SPY — not proven |

## 5. Validated Alternative (Non-Directional)

Range/risk forecasting (`range-prod-v1`, 11 assets: ES/NQ/CL/SPY/QQQ/DIA/HYG/LQD/USDJPY/BTC/ETH) predicts *magnitude* not *direction* — DSR 0.417, below the 0.95 promotion threshold. Not ready for capital.

## 6. Conclusion

**No picks made. No trading advice given. No simulated real capital deployed.** Directional edge is null across all classes. Research path forward is alternative information sources (order flow, sentiment, macro, cross-asset), not price-only technicals or analyst ratings.