#!/usr/bin/env python3
"""Live-eligibility scan as of 2026-12-05. PAPER ONLY.
Checks current state of hub strategies with calendar/technical conditions:
 - PC-09 (gated): Jan-microcap seasonal, entry = last 5 Dec sessions, px<$3, gate SPY>SMA200
 - R2 seasonality (EQUITY): long window Nov-Apr -> active now
 - CRYPTO_BB_BREAKOUT: close > BB(20,2) upper
 - HERMES-N04 donchian20 futures breakout
 - VXX contango trend state
"""
import csv, os, glob, statistics as st
from datetime import date, datetime

ROOT = '/home/eaguiar2015/findtorontoevents_antigravity.ca'
HUB = os.path.join(ROOT, 'data/cache/hub_scan')
TODAY = date(2026, 12, 5)

def load_csv(path):
    out = []
    with open(path) as f:
        for row in csv.DictReader(f):
            k = {kk.lower(): vv for kk, vv in row.items()}
            try:
                d = datetime.strptime(k['date'][:10], '%Y-%m-%d').date()
                out.append(dict(date=d, o=float(k['open']), h=float(k['high']),
                                l=float(k['low']), c=float(k['close'])))
            except Exception:
                pass
    out.sort(key=lambda r: r['date'])
    return out

def load(sym):
    p = os.path.join(HUB, f'{sym}_1d.csv')
    return load_csv(p) if os.path.exists(p) else []

def sma(cl, i, n):
    if i + 1 < n: return None
    return sum(cl[i-n+1:i+1]) / n

print(f"=== LIVE ELIGIBILITY SCAN {TODAY} (PAPER ONLY) ===\n")

# --- SPY gate + R2 seasonality
spy = load('SPY')
sc = [r['c'] for r in spy]
last = spy[-1]
s200 = sma(sc, len(sc)-1, 200)
gate = last['c'] > s200
print(f"SPY last {last['date']} close={last['c']:.2f} SMA200={s200:.2f} gate(SPY>SMA200)={gate}")
print(f"R2 seasonality (Nov-Apr long window): ACTIVE now (Dec). SPY proxy held-to-Apr.")
print(f"PC-09 gate for Dec-24..31 entries: {'OPEN (will take entries)' if gate else 'CLOSED (skip season)'} -- re-check on 2026-12-24\n")

# --- penny universe pre-screen: <$3 and liquid-ish, active in cache
print("PC-09 penny pre-screen (last close < $3, data fresh to Nov/Dec 2026):")
picks = []
for p in sorted(glob.glob(os.path.join(ROOT, 'data/cache/penny/*_1d_5y.csv'))):
    sym = os.path.basename(p).split('_')[0]
    bars = load_csv(p)
    if not bars: continue
    l = bars[-1]
    if l['date'] < date(2026, 11, 20): continue   # stale feed
    if l['c'] < 3.0:
        vol = sum(b['c'] for b in bars[-20:]) / 20 if len(bars) >= 20 else l['c']
        picks.append((sym, l['date'], l['c']))
for sym, d, c in picks:
    print(f"  {sym:<10} last {d} close ${c:.2f}")
print(f"  ({len(picks)} candidates; final PC-09 entries = lowest-priced <$3 during Dec 24-31 if gate open)")
print()

# --- crypto BB breakout current signals
print("CRYPTO_BB_BREAKOUT current state (close vs BB(20,2) upper):")
for s in ['BTC-USD','ETH-USD','SOL-USD','LTC-USD','XRP-USD','BNB-USD']:
    b = load(s)
    if len(b) < 25: continue
    cl = [r['c'] for r in b]
    i = len(cl)-1
    m = sma(cl, i, 20)
    sd = st.pstdev(cl[i-19:i+1])
    up = m + 2*sd
    sig = 'LONG SIGNAL' if cl[i] > up else 'no'
    print(f"  {s:<8} close={cl[i]:.2f} bb_up={up:.2f} bb_mid={m:.2f} -> {sig}")
print()

# --- futures donchian20 (HERMES-N04)
print("HERMES-N04 donchian20/40/2atr current state:")
for s in ['GC_F','SI_F','CL_F','HG_F','NG_F']:
    b = load(s)
    if len(b) < 25: continue
    cl = [r['c'] for r in b]
    i = len(cl)-1
    hh20 = max(r['h'] for r in b[i-20:i])
    ll20 = min(r['l'] for r in b[i-20:i])
    # ATR14
    trs = [max(b[j]['h']-b[j]['l'], abs(b[j]['h']-b[j-1]['c']), abs(b[j]['l']-b[j-1]['c'])) for j in range(i-13, i+1)]
    a = sum(trs)/len(trs)
    if cl[i] > hh20: sig = f"LONG breakout (stop {hh20-2*a:.2f} = hh20-2atr)"
    elif cl[i] < ll20: sig = f"SHORT breakout (strategy is long-only? hub rule long/short -> here long-only reimpl => skip)"
    else: sig = 'no breakout'
    print(f"  {s:<5} close={cl[i]:.2f} hh20={hh20:.2f} ll20={ll20:.2f} atr={a:.2f} -> {sig}")
print()

# --- VXX contango trend state
vxx = load('VXX'); vix = load('VIX'); v3 = load('VIX3M')
if vxx and vix and v3:
    cl = [r['c'] for r in vxx]
    i = len(cl)-1
    m20 = sma(cl, i, 20); m200 = sma(cl, i, 200) if len(cl) >= 200 else None
    # contango = VIX3M > VIX
    dmap3 = {r['date']: r['c'] for r in v3}; dmap = {r['date']: r['c'] for r in vix}
    dd = vxx[-1]['date']
    k = None
    for r in reversed(vxx):
        if r['date'] in dmap and r['date'] in dmap3:
            k = r['date']; break
    cont = dmap3[k] > dmap[k] if k else None
    trend = (m200 and cl[i] > m200)
    print(f"VXX contango-trend state: VXX={cl[i]:.2f} sma200={'%.2f'%m200 if m200 else 'NA'} above200={trend} contango(VIX3M>VIX)={cont} ({k})")
    print(f"  -> published OPTIONS leader trades LONG VXX in contango+uptrend: {'ELIGIBLE' if (cont and trend) else 'NOT eligible now'}")
    print()

print("Scan complete. All cards PAPER ONLY.")
