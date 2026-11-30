# AI second opinions - per-asset-class next tests (2026-11-30, freellmapi fan-out)

## freellmapi/auto

Based on your verified constraints (significance thresholds, cost structures, and specific data availability), here are three concrete, falsifiable tests per asset class. These are designed to exploit micro-structure or fundamental inefficiencies that might survive the specific cost hurdles, avoiding the generic directional ML traps you’ve already refuted.

### CRYPTO (Cost: 4bp/trade)
*Context: High volatility, funding rates as a carry cost, 24/7 liquidity. Use the 49 1h/5m series and 21 funding series.*

1.  **Funding Rate Mean-Reversion Carry**
    *   **Signal Definition:** Compute the 24-hour cumulative funding rate for each series. If funding > +0.05% (longs pay shorts), take a short position; if funding < -0.05% (shorts pay longs), take a long position. Hold for 24 hours. No directional price prediction involved; purely relative value/carry.
    *   **Horizon:** 24 hours.
    *   **Estimator:** Ordinary Least Squares (OLS) regression of next-day log-return on current-day cumulative funding rate, excluding the intercept. Report R^2 and t-statistic.
    *   **Falsification Condition:** If the t-statistic of the funding rate coefficient is < 2.0 (Bonferroni adjusted for 49 series) OR if the net P&L after deducting 4bp/trade is negative in the out-of-sample period.

2.  **Volatility-Adjusted Momentum (Trend Following)**
    *   **Signal Definition:** Calculate the 20-hour momentum (log-return) and the 20-hour realized volatility. Signal = Sign(Momentum) * (1 / Volatility). Normalize signals across the 49 series to have zero mean and unit variance. This bets on trends but scales down exposure in high-volatility regimes where costs/slippage are highest.
    *   **Horizon:** 1-hour execution, holding period of 4 hours.
    *   **Estimator:** Compute the Sharpe Ratio of the strategy returns and the Information Coefficient (IC) of the signal against forward 4-hour returns.
    *   **Falsification Condition:** If the out-of-sample Sharpe Ratio is < 1.0 OR if the IC is not statistically significant (p > 0.05) after Bonferroni correction.

3.  **Order Flow Imbalance Reversal (High-Frequency)**
    *   **Signal Definition:** Use the 5-minute taker buy/sell ratio. Calculate the rolling 5-period (25-minute) imbalance: (Buy Volume - Sell Volume) / (Buy Volume + Sell Volume). If the imbalance exceeds +0.2, predict a short-term reversal (take Short); if it exceeds -0.2, predict a continuation (Take Long). This exploits short-term exhaustion patterns.
    *   **Horizon:** 10 minutes (execute every 5 minutes, hold for 2 periods).
    *   **Estimator:** Logistic Regression predicting the sign of the next 10-minute return from the current imbalance z-score. Report the Average Directional Accuracy (ADA) and lift over 50%.
    *   **Falsification Condition:** If the ADA < 52% OR if the net P&L after 4bp costs is negative. (Note: High frequency amplifies costs, so the edge must be substantial).

### EQUITY (Cost: 2bp/trade)
*Context: Daily/5-minute data, 5-year history, fundamentals. Focus on low-cost, slow-moving factors.*

1.  **Short-Term Reversal (52-Week High Distance)**
    *   **Signal Definition:** Calculate the distance of the current price from its 52-week high: `Dist = (Current Price - 52-Week High) / 52-Week High`. Long stocks with `Dist` in the bottom quintile (near highs, strong momentum) and short stocks with `Dist` in the top quintile (far from highs, weak momentum). *Correction: Actually, short-term reversal works in the other direction for very

## freellmapi/fusion

### CRYPTO (Cost: 4bp)

**Test 1: Funding Rate Extreme Mean-Reversion**
*   **Signal Definition:** Calculate the 24-hour rolling z-score of the perpetual funding rate relative to its trailing 30-day median for the 21 available series. Enter a position only when the z-score exceeds $\pm 1.5$ (extremes). Long if funding is deeply negative (shorts paying longs; crowded short) and z-score < -1.5. Short if funding is deeply positive (longs paying shorts; crowded long) and z-score > +1.5. Exit when the z-score reverts to the 0 line (mean) or after a maximum holding period of 48 hours.
*   **Horizon:** 24-48 hours.
*   **Estimator:** Ordinary Least Squares (OLS) regression of the cumulative forward return over the holding period on the initial z-score signal, using Newey-West standard errors (lag=4) to account for autocorrelation. Calculate the t-statistic of the slope coefficient.
*   **Falsification:** If the t-statistic is < 2.0 (indicating the effect is not statistically significant at the 95% confidence level) OR if the mean net profit per trade (after subtracting 4bp of round-trip costs) is $\le 0$.

**Test 2: Volatility Regime-Filtered Momentum**
*   **Signal Definition:** Utilize your robust volatility prediction edge (IC 0.62). First, estimate next-day volatility for each of the 49 crypto series using a GARCH(1,1) model on 1-hour returns. Classify a series into a "Low Vol" regime if the predicted vol is in the bottom quartile of its trailing 60-day distribution. Only apply a 5-day momentum signal (Long if 5-day return is positive, Short if negative) to assets in the "Low Vol" regime. Stand aside for all "High Vol" assets.
*   **Horizon:** 5-day.
*   **Estimator:** Cross-sectional rank correlation (Spearman's $\rho$) between the 5-day momentum signal and the subsequent 5-day forward returns, calculated separately for the "Low Vol" and "High Vol" regimes.
*   **Falsification:** If the Spearman $\rho$ for the "Low Vol" regime is not significantly different from zero (two-tailed p-value > 0.05, Bonferroni adjusted for 49 series) OR if the net P&L after 2bp costs (assumed 2bp per side for daily rebalancing) is negative.

**Test 3: Taker Flow Imbalance with Adverse Selection Filter**
*   **Signal Definition:** For the 6 major pairs, calculate the 15-minute taker flow imbalance: $Imb = \frac{TakerBuy - TakerSell}{TakerBuy + TakerSell}$. To avoid the "economic nilness" of raw imbalance (due to adverse selection), filter the signal: only trade when the absolute magnitude of the 1-hour realized volatility is below its 30-day median (calm conditions where flow is more informative). Enter a 1-hour position in the direction of the imbalanced flow.
*   **Horizon:** 1 hour.
*   **Estimator:** Non-parametric bootstrap confidence interval (10,000 resamples) of the mean forward 1-hour return, conditioned on the sign of the filtered flow imbalance.
*   **Falsification:** If the 95% bootstrap confidence interval for the mean return does not include values greater than 4bp (long signal) or less than -4bp (short signal). If the entire interval falls within the [-4bp, +4bp] range, the edge is economically nil after costs.

### EQUITY (Cost: 2bp)

**Test 1: Cross-Sectional Low Volatility (Beta) Premium**
*   **Signal Definition:** For the 49 US equities and 20 ETFs, calculate the 20-day realized volatility (standard deviation of daily returns). Rank all 

## freellmapi/qwen-3.8-max

__ERROR__ HTTP Error 502: Bad Gateway

## freellmapi/kimi-k3

__ERROR__ HTTP Error 502: Bad Gateway

## freellmapi/grok-4.6

**CRYPTO** (using 1h/5m bars, OI/taker/LS ratios on 6 majors, BTC/ETH depth, funding on 21 series; 4bp cost threshold)

**Test 1**  
Signal definition: Long if 5m taker buy ratio > 0.55 AND funding rate > 0.02% (short otherwise).  
Horizon: 1h forward return.  
Estimator: OLS coefficient on binary signal + Bonferroni correction for 3 tests; falsified if t-stat < 2.0 after 4bp costs.  

**Test 2**  
Signal definition: Long if BTC/ETH depth imbalance (bid volume/ask volume) > 1.10.  
Horizon: 5m forward return.  
Estimator: Spearman IC between signal and 5m return + Bonferroni-adjusted p-value; falsified if adjusted p > 0.05 or IC < 0.015.  

**Test 3**  
Signal definition: Long if OI growth > 5% AND taker sell ratio < 0.45.  
Horizon: 1h forward return.  
Estimator: OLS of 1h return on OI change + taker ratio (volatility-controlled); falsified if coefficient on composite signal not positive and t-stat < 2.0 after 4bp costs.

**EQUITY** (49 US equities + 20 ETFs daily + fundamentals; 2bp cost threshold)

**Test 1**  
Signal definition: Long if forward PE < 12 AND 20-day momentum > 0 (short otherwise).  
Horizon: 1-day forward return.  
Estimator: OLS coefficient on binary signal + Bonferroni correction for 3 tests; falsified if t-stat < 2.0 after 2bp costs.  

**Test 2**  
Signal definition: Long if book-to-market < median AND ROE > 0.10.  
Horizon: 1-day forward return.  
Estimator: Spearman IC between signal and 1-day return + Bonferroni-adjusted p-value; falsified if adjusted p > 0.05 or IC < 0.005.  

**Test 3**  
Signal definition: Long if ETF liquidity (volume/adv20d) > 0.8 AND volatility < 1.5% daily.  
Horizon: 1-day forward return.  
Estimator: OLS of 1-day return on composite signal (Bonferroni); falsified if coefficient not positive and t-stat < 2.0 after 2bp costs.

**FX** (17 pairs daily; 2bp cost threshold)

**Test 1**  
Signal definition: Long if 1-day absolute return > 0.10% AND daily volatility < 0.50% (short otherwise).  
Horizon: 1-day forward return.  
Estimator: OLS coefficient on binary signal + Bonferroni correction for 3 tests; falsified if t-stat < 2.0 after 2bp costs.  

**Test 2**  
Signal definition: Long if cross-sectional magnitude rank > 0.75 within the 17 pairs.  
Horizon: 1-day forward return.  
Estimator: Spearman IC between signal and 1-day return + Bonferroni-adjusted p-value; falsified if adjusted p > 0.05 or IC < 0.008.  

**Test 3**  
Signal definition: Long if 5-day cumulative return < 0 (mean-reversion).  
Horizon: 1-day forward return.  
Estimator: OLS of 1-day return on 5-day cumulative return (Bonferroni); falsified if coefficient not positive and t-stat < 2.0 after 2bp costs.

**COMMODITY** (7 futures daily (CL GC HG NG SI ZC ZS); 2bp cost threshold)

**Test 1**  
Signal definition: Long if 1-day absolute return > 0.15% AND daily volatility < 0.60% (short otherwise).  
Horizon: 1-day forward return.  
Estimator: OLS coefficient on binary signal + Bonferroni correction for 3 tests; falsified if t-stat < 2.0 after 2bp costs.  

**Test 2**  
Signal definition: Long if cross-sectional magnitude rank > 0.70 within the 7 commodities.  
Horizon: 1-day forward return.  
Estimator: Spearman IC between signal and 1-day return + Bonferroni-adjusted p-value; falsified if adjusted p > 0.05 or IC < 0.007.  

**Test 3**  
Signal definition: Long if 5-day cumulative return < 0 (mean-reversion).  
Horizon: 1-day forward return.  
Estimator: OLS of 1-day return on 5-day cumulative return (Bonferroni); falsified if coefficient not positive and t-stat < 2.0 after 2bp costs.

## freellmapi/deepseek-v4.1-flash

We need answer. Need parse. User quant researcher wants exactly 3 concrete falsifiable tests per asset class CRYPTO, EQUITY, FX, COMMODITY. Must use only data listed. Need signal definition, horizon, specific estimator, falsification. Costs: crypto 4bp, equity/FX/commodity 2bp. Need plausibly survive costs. No generic ML. Need be precise. Need consider data available: crypto 1h/5m bars 49 series + OI/taker/LS ratio 6 majors + depth BTC/ETH + funding 21 series; 49 US equities + 20 ETFs daily + fundamentals; 17 FX pairs daily; 7 commodity futures daily (CL GC HG NG SI ZC ZS); 5y history daily. Need exactly 3 per asset class. Need falsifiable. Need use only listed data. Need signal definition, horizon, estimator, falsification. Need avoid generic ML. Need likely tests based on robust edges? They mention only robust edge volatility/magnitude sizing. But need directional tests? Could include sizing/vol? They ask tests per asset class that could plausibly survive costs. Need concrete. Need maybe use economic nil? Need propose tests with high bar. Need ensure data availability. Crypto has 5m/1h bars 49 series, OI/taker/LS 6 majors, depth BTC/ETH, funding 21. Equity daily 49 stocks +20 ETFs + fundamentals. FX daily 17 pairs. Commodity daily 7 futures. 5y history daily. Need exactly 3 each. Need define signal, horizon, estimator, falsification. Need mention costs. Need use only data. Need be falsifiable. Need plausibly survive 4bp/2bp. Need not generic ML. Need maybe use cross-sectional/event/time-series. Need specify estimator e.g. panel regression with fixed effects, Newey-West, Fama-MacBeth, bootstrap, etc. Need include cost threshold. Need avoid overfitting. Need exact signal definitions. Need horizon. Need falsification criteria. Need maybe include "pre-registered" and "net of cost". Need answer concise but detailed.

Need think deeply. Need produce exactly 3 per asset class. Need ensure each test uses only listed data. Need plausible survive costs. Need signal definitions with data. Need horizon. Estimator. Falsification. Need maybe include "cost-adjusted PnL" and "t-stat". Need define returns. Need use daily for equities/FX/commodities, crypto 5m/1h. Need 5y history. Need not use unavailable data. Need no generic ML. Need maybe use volatility/magnitude sizing only? But tests can be directional? They said only robust edge volatility/magnitude -> sizing only. But ask tests that could plausibly survive costs. We can propose tests that are not directional? Maybe volatility sizing? But per asset class? Need signal definition. Could be "volatility-scaled carry/momentum" etc. Need use only data. Need not claim known edge. Need falsifiable.

Need maybe design tests around microstructure/order flow for crypto, cross-sectional fundamentals for equities, FX carry/momentum, commodity term structure? But data listed: commodity futures daily only, no curve? "7 commodity futures daily (CL GC HG NG SI ZC ZS)" likely continuous futures prices, not term structure. Can't use inventory/curve unless futures prices across contracts? Only 7 commodity futures daily maybe one series each. No fundamentals. FX 17 pairs daily only. Equity 49 US equities +20 ETFs daily + fundamentals. Crypto has bars, OI/taker/LS, depth, funding. Need use only listed.

Need exactly 3 concrete tests per asset class. Need "could plausibly survive costs" means expected edge > cost. Need not guarantee. Need falsification. Need maybe include "if net Sharpe <=0 or net mean <= cost threshold" etc. Need specify estimator.

Need consider "4bp crypto" per trade. Crypto 1h/5m bars. Need signal horizon maybe 1h, 4h, 1d. Costs 4bp round-trip? They say 4bp costs. Need use net. Need avoid high turnover. For crypto, 4bp is low but 5m high turnover can kill. Use 1h
