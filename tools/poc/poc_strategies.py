"""
poc_strategies.py — one runnable, price-data-driven implementation per named
fleet strategy. Each function takes a close/ohlc array and returns a signal
vector (+1 long, -1 short, 0 flat). These are faithful PoC restatements of the
strategy *names* as implemented in the fleet's signal writers; they recompute
the signal from raw bars (the thing the ledger-based verdict never does).

Implemented strategies:
  - forex_rsi2_mean_reversion  RSI(2) mean reversion, <10 buy / >90 sell
  - forex_zscore_200d_fade     200d z-score fade, |z|>1 long-revert
  - commodity_momentum          63/21 momentum cross (long when fast>slow)
  - commodity_rsi_divergence    RSI(14) divergence vs price (long bullish div)
  - rapid_momentum_filter_mut   20d return > 0 and price > 20d SMA (momentum filter)
  - luxalgo_confluence          confluence: RSI + MACD + EMA20/50 agree
  - claude_ml_moderate_mut     ML-moderated: score = combo of the above, gated by
                                200d regime (above=long bias, below=flat/short)
  - etf_dual_momentum          6m (126d) vs 1m (21d) cross, long/flat
"""
import numpy as np


def _rsi(close, n=14):
    c = np.asarray(close, dtype=float)
    d = np.diff(c)
    up = np.where(d > 0, d, 0.0)
    dn = np.where(d < 0, -d, 0.0)
    # Wilder smoothing
    ru = np.zeros(len(c)); rd = np.zeros(len(c))
    ru[n] = up[:n].mean(); rd[n] = dn[:n].mean()
    for i in range(n + 1, len(c)):
        ru[i] = (ru[i-1] * (n-1) + up[i-1]) / n
        rd[i] = (rd[i-1] * (n-1) + dn[i-1]) / n
    rs = ru / np.maximum(rd, 1e-12)
    rsi = 100 - 100 / (1 + rs)
    rsi[:n] = 50.0
    return rsi


def _sma(arr, n):
    a = np.asarray(arr, dtype=float)
    out = np.full(len(a), np.nan)
    for i in range(n - 1, len(a)):
        out[i] = a[i - n + 1:i + 1].mean()
    return out


def _ema(arr, n):
    a = np.asarray(arr, dtype=float)
    out = np.full(len(a), np.nan)
    k = 2 / (n + 1)
    if len(a) > 0:
        out[0] = a[0]
    for i in range(1, len(a)):
        out[i] = a[i] * k + out[i-1] * (1 - k)
    return out


def _zscore(arr, n):
    a = np.asarray(arr, dtype=float)
    m = _sma(a, n)
    s = np.full(len(a), np.nan)
    for i in range(n - 1, len(a)):
        s[i] = a[i - n + 1:i + 1].std()
    return (a - m) / np.maximum(s, 1e-12)


def forex_rsi2_mean_reversion(close):
    r = _rsi(close, 2)
    sig = np.zeros(len(close))
    sig[r < 10] = 1.0
    sig[r > 90] = -1.0
    return sig


def forex_zscore_200d_fade(close):
    z = _zscore(close, 200)
    sig = np.zeros(len(close))
    sig[z > 1.0] = -1.0      # fade extended rally
    sig[z < -1.0] = 1.0      # fade extended selloff
    return sig


def commodity_momentum(close, fast=21, slow=63):
    f = _sma(close, fast); s = _sma(close, slow)
    sig = np.zeros(len(close))
    sig[f > s] = 1.0
    return sig


def commodity_rsi_divergence(close):
    r = _rsi(close, 14)
    sig = np.zeros(len(close))
    # look back 5 bars: price makes lower low but RSI makes higher low -> bullish
    for i in range(6, len(close)):
        ll = close[i] < min(close[i-5:i])
        rsi_ll = r[i] > r[np.argmin(close[i-5:i]) + i - 5]
        if ll:
            sig[i] = 1.0
        elif close[i] > max(close[i-5:i]) and r[i] < r[np.argmax(close[i-5:i]) + i - 5]:
            sig[i] = -1.0
    return sig


def rapid_momentum_filter_mut(close):
    ret20 = np.zeros(len(close))
    sma20 = _sma(close, 20)
    for i in range(20, len(close)):
        ret20[i] = close[i] / close[i-20] - 1
    sig = np.zeros(len(close))
    sig[(ret20 > 0) & (close > sma20)] = 1.0
    return sig


def luxalgo_confluence(close):
    r = _rsi(close, 14)
    macd = _ema(close, 12) - _ema(close, 26)
    e20 = _ema(close, 20); e50 = _ema(close, 50)
    sig = np.zeros(len(close))
    for i in range(50, len(close)):
        bull = r[i] > 50 and macd[i] > 0 and close[i] > e20[i] > e50[i]
        bear = r[i] < 50 and macd[i] < 0 and close[i] < e20[i] < e50[i]
        if bull: sig[i] = 1.0
        elif bear: sig[i] = -1.0
    return sig


def claude_ml_moderate_mut(close):
    r = _rsi(close, 14)
    macd = _ema(close, 12) - _ema(close, 26)
    sma200 = _sma(close, 200)
    sig = np.zeros(len(close))
    for i in range(200, len(close)):
        regime = close[i] > sma200[i]
        raw = (r[i] - 50) / 50.0 + np.tanh((macd[i] if not np.isnan(macd[i]) else 0) / max(close[i], 1e-9) * 1e3)
        if regime and raw > 0.1:
            sig[i] = 1.0
        elif not regime and raw < -0.1:
            sig[i] = -1.0
    return sig


def etf_dual_momentum(close):
    fast = _sma(close, 21); slow = _sma(close, 126)
    sig = np.zeros(len(close))
    sig[fast > slow] = 1.0
    return sig
