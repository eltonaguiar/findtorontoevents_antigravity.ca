#!/usr/bin/env python3
"""Nextgen crypto engine — BTC multi-timeframe momentum + vol-scaled trend.

Exact source for HERMES-CRYPTO-MTF20-50 / MTF20-100 / VOLTREND20 (strategy
hub submissions, 2026-12-05). Data: yfinance daily closes via the nextgen
cache_fix loader. Returns net of 40bps round-trip cost.

LEDGER CONTRACT for VOLTREND20: bt_voltrend returns (entry_date, exit_date,
entry_px, exit_px, gross_pct, sign, scale). gross_pct = sign * scale *
(exit_px/entry_px - 1), so the ledger MUST stamp per-trade side = "SHORT" when
sign < 0 (else "LONG") and lev = scale; without them the row's own prices cannot
reconcile with its own return (the 2026-12-05 submission stamped every one of
its 4,412 trades "LONG" — 1,973 of them were shorts).
"""
import math
def bt_mtf(prices, fast, med, hold):
    out = []
    for i in range(max(fast, med), len(prices)-1):
        fr = prices[i][1]/prices[i-fast][1]-1 if prices[i-fast][1]>0 else 0
        mr = prices[i][1]/prices[i-med][1]-1 if prices[i-med][1]>0 else 0
        if fr > 0 and mr > 0:
            ep, xp = prices[i][1], prices[min(i+hold, len(prices)-1)][1]
            out.append((prices[i][0], prices[min(i+hold, len(prices)-1)][0], ep, xp, xp/ep-1))
    return out

def bt_voltrend(prices, lb, vp, vt):
    out = []
    for i in range(max(lb, vp), len(prices)-1):
        past = prices[i-lb][1]
        if past <= 0: continue
        sign = 1 if prices[i][1] > past else -1
        rets = [prices[j][1]/prices[j-1][1]-1 for j in range(i-vp+1, i+1)]
        vol = math.sqrt(sum(r*r for r in rets)/len(rets)*252) if rets else .2
        scale = max(.1, min(3.0, vt/max(vol, .05)))
        hold = max(1, min(21, len(prices)-i-1))
        ep, xp = prices[i][1], prices[i+hold][1]
        out.append((prices[i][0], prices[i+hold][0], ep, xp,
                    sign*scale*(xp/ep-1), "SHORT" if sign < 0 else "LONG", scale))
    return out
