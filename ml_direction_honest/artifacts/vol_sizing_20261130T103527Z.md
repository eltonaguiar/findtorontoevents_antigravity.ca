# Volatility sizing model — 20261130T103527Z

**Verdict:** VOL_FORECAST_USABLE

- OOS rows: 128,648 across 10 symbols
- MAE model 159.8bp vs constant 186.8bp vs trailing 174.4bp
- R² 0.3111, Spearman IC 0.621, quintiles monotone: True
- Realized vol per predicted quintile (bp): {0: 194.1303804249394, 1: 285.3089460611557, 2: 350.28767373216044, 3: 422.3073552415168, 4: 643.8817078857054}
- Vol-targeting: ann vol 92% -> 72%, max DD -88.5% -> -84.2%

Per symbol:

- BTCUSDT: IC 0.596, R² 0.278, vol 58%->47%, DD -77.0%->-64.6%
- ETHUSDT: IC 0.585, R² 0.291, vol 75%->61%, DD -81.1%->-71.2%
- BNBUSDT: IC 0.646, R² 0.330, vol 74%->52%, DD -72.4%->-62.9%
- SOLUSDT: IC 0.578, R² 0.302, vol 98%->80%, DD -96.6%->-85.7%
- XRPUSDT: IC 0.581, R² 0.298, vol 97%->72%, DD -84.5%->-85.3%
- ADAUSDT: IC 0.517, R² 0.241, vol 96%->81%, DD -95.5%->-96.6%
- DOGEUSDT: IC 0.569, R² 0.270, vol 133%->84%, DD -92.9%->-92.5%
- DOTUSDT: IC 0.543, R² 0.206, vol 88%->74%, DD -98.8%->-99.0%
- AVAXUSDT: IC 0.559, R² 0.265, vol 100%->84%, DD -95.8%->-97.3%
- LINKUSDT: IC 0.560, R² 0.291, vol 98%->83%, DD -90.4%->-87.2%

Sizing is risk control; it makes no directional claim.
