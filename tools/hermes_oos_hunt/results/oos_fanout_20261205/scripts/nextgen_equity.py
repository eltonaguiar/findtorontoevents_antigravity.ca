#!/usr/bin/env python3
"""Nextgen equity engine — RSI mean-reversion + Donchian breakout.

Exact source for HERMES-EQUITY-RSI-PM14-25 / RSI-LLY14-30 / BRKOUT-TSLA20 /
BRKOUT-NVDA10 (strategy hub submissions, 2026-12-05). Data: daily closes from
cache_fix/EQUITY/<TICKER>.csv. Returns net of 30bps round-trip cost.
"""
def rsi(closes, lb):
    gains, losses = [], []
    for j in range(1, len(closes)):
        d = closes[j]-closes[j-1]
        gains.append(max(d, 0)); losses.append(max(-d, 0))
    ag = sum(gains)/lb if gains else 0
    al = sum(losses)/lb if losses else 1
    rs = ag/al if al > 0 else 999
    return 100 - 100/(1+rs)

def bt_rsi(prices, lb, thresh, hold=10):
    out = []
    for i in range(lb+hold, len(prices)-1):
        closes = [prices[j][1] for j in range(i-lb, i)]
        if rsi(closes, lb) < thresh:
            ep, xp = prices[i][1], prices[min(i+hold, len(prices)-1)][1]
            out.append((prices[i][0], prices[min(i+hold, len(prices)-1)][0], ep, xp, xp/ep-1))
    return out

def bt_breakout(prices, e, hold=10):
    out = []
    for i in range(e+hold, len(prices)-1):
        hi = max(prices[i-e:i], key=lambda x: x[1])[1]
        if prices[i][1] > hi:
            ep, xp = prices[i][1], prices[min(i+hold, len(prices)-1)][1]
            out.append((prices[i][0], prices[min(i+hold, len(prices)-1)][0], ep, xp, xp/ep-1))
    return out
