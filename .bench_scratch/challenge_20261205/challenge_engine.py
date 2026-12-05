#!/usr/bin/env python3
"""
Per-asset-class strategy CHALLENGE vs strategies_merged.html benchmark.
Pre-registered 2026-12-05T17:23Z BEFORE any results seen. Rules fixed a
priori from economic priors; NO parameter sweeps after seeing output.

Data: data/cache/hub_scan daily OHLC (real yfinance cache, through 2026-12-05)
      data/cache/fred  (DFF, T10Y2Y, DGS10, DFII10, T10YIE)
Metric: mean net % per trade + t-stat, all-time and OOS (entry >= 2025-01-01).
Costs applied as stated per rule (bps round trip).

Benchmark leaders being challenged (from docs/strategies_hub.json 2026-12-05):
  CRYPTO    CRYPTO_BB_BREAKOUT  mean=11.74 t=4.12 n=375 (40 bps)
  EQUITY    R2_best_six_months  mean=5.37  t=4.92 n=102 (30 bps)
  COMMODITY HERMES-N03          mean=1.91  t=3.69 n=637 (10 bps)
  ETF       ET-03/ETF-SWEEP-1   mean=2.26  t=2.34 (8 bps)
  FOREX     HERMES-02           mean=0.39  t=4.51 n=86  (3 bps)
  FUTURES   HERMES-N04          mean=1.52  t=3.26 n=625 (10 bps)
  MEMECOIN  HERMES-N05          mean=8.11  t=2.18 n=125
  OPTIONS   OPTIONS_VXX_CONTANGO_TREND mean=1.72 t=2.11 n=136
  BOND      (no row passed n>=30 & t>=2)  best: BOND_TLT_TREND 2.60 t=1.03 n=21
  PENNY     PC-09               mean=11.27 t=4.27 n=154 (30 bps)
"""
import csv, math, os, statistics as st
from datetime import date, datetime

ROOT = '/home/eaguiar2015/findtorontoevents_antigravity.ca'
SCAN = os.path.join(ROOT, 'data/cache/hub_scan')
FRED = os.path.join(ROOT, 'data/cache/fred')

def load_ohlc(sym):
    """Load hub_scan CSV -> list of dicts with date, o,h,l,c sorted."""
    path = os.path.join(SCAN, f'{sym}_1d.csv')
    out = []
    with open(path) as f:
        rd = csv.DictReader(f)
        for row in rd:
            k = {kk.lower(): vv for kk, vv in row.items()}
            try:
                d = datetime.strptime(k['date'][:10], '%Y-%m-%d').date()
                out.append(dict(date=d, o=float(k['open']), h=float(k['high']),
                                l=float(k['low']), c=float(k['close'])))
            except (KeyError, ValueError, TypeError):
                continue
    out.sort(key=lambda r: r['date'])
    return out

def load_fred(name):
    path = os.path.join(FRED, f'{name}.csv')
    out = {}
    with open(path) as f:
        rd = csv.DictReader(f)
        cols = [c for c in (rd.fieldnames or []) if c.lower() not in ('date', 'observation_date')]
        dcol = 'date' if any(c.lower() == 'date' for c in (rd.fieldnames or [])) else 'observation_date'
        for row in rd:
            k = {kk.lower(): vv for kk, vv in row.items()}
            try:
                d = datetime.strptime(k[dcol][:10], '%Y-%m-%d').date()
                v = float(row[cols[0]] or 'nan')
                if v == v:
                    out[d] = v
            except (KeyError, ValueError, TypeError):
                continue
    return dict(sorted(out.items()))

def sma(vals, i, n):
    if i + 1 < n: return None
    return sum(vals[i-n+1:i+1]) / n

def atr(bars, i, n=14):
    if i < n: return None
    trs = []
    for j in range(i-n+1, i+1):
        pc = bars[j-1]['c']
        trs.append(max(bars[j]['h']-bars[j]['l'], abs(bars[j]['h']-pc), abs(bars[j]['l']-pc)))
    return sum(trs)/n

def rsi(bars, i, n=14):
    if i < n: return None
    gains = losses = 0.0
    for j in range(i-n+1, i+1):
        ch = bars[j]['c'] - bars[j-1]['c']
        if ch >= 0: gains += ch
        else: losses -= ch
    if losses == 0: return 100.0
    rs = (gains/n) / (losses/n)
    return 100 - 100/(1+rs)

def tstat(nets):
    if len(nets) < 3: return None
    s = st.stdev(nets)
    return None if s == 0 else (st.mean(nets)/(s/math.sqrt(len(nets))))

def stats(nets, label):
    n = len(nets)
    m = round(st.mean(nets), 4) if n else None
    t = round(tstat(nets), 2) if n >= 3 else None
    wr = round(100*sum(1 for x in nets if x > 0)/n, 1) if n else None
    return dict(label=label, n=n, mean=m, t=t, win=wr)

# ---------------------------------------------------------------- engine
def run_rule(name, cls, bars_map, gen_trades, cost_bps, oos_from=date(2025,1,1)):
    trades = gen_trades(bars_map)
    for t in trades:
        t['net'] = t['gross'] - cost_bps/100.0
    nets_all = [t['net'] for t in trades]
    nets_oos = [t['net'] for t in trades if t['entry'] >= oos_from]
    last = trades[-1] if trades else None
    open_pos = getattr(gen_trades, 'open_state', None)
    return dict(name=name, cls=cls, cost=cost_bps,
                all=stats(nets_all, 'all'), oos=stats(nets_oos, 'oos>=2025'),
                trades=trades, live=open_pos)

def ls(bars, sig_fn, hold, atr_mult):
    """Signal at close i, entry next open, ATR stop (stop-first intrabar) or time exit."""
    closes = [b['c'] for b in bars]
    out = []
    i = 0
    while i < len(bars) - 1:
        if sig_fn(bars, closes, i):
            e = bars[i+1]
            a = atr(bars, i) or 0
            stop = e['o'] - atr_mult*a if atr_mult else None
            j = i+1
            exit_px = None; exit_idx = None; reason = 'TIME'
            while j < min(i+1+hold+1, len(bars)):
                b = bars[j]
                if stop is not None and b['l'] <= stop:
                    exit_px, exit_idx, reason = stop, j, 'STOP'; break
                j += 1
            if exit_px is None:
                exit_idx = min(i+1+hold, len(bars)-1)
                exit_px, reason = bars[exit_idx]['c'], 'TIME'
            gross = 100*(exit_px - e['o'])/e['o']
            out.append(dict(entry=e['date'], exit=bars[exit_idx]['date'],
                            gross=gross, reason=reason))
            i = exit_idx + 1
        else:
            i += 1
    return out

def multi(sym_bars, per_sym_gen):
    out = []
    for s, bars in sym_bars.items():
        for t in per_sym_gen(bars):
            t['sym'] = s; out.append(t)
    return sorted(out, key=lambda t: t['entry'])

# ============================================================ BENCHMARK REPRO
def bench_crypto_bb(bm):
    """CRYPTO_BB_BREAKOUT reimpl: long close > BB(20,2) upper, exit close < BB mid."""
    def gen(bars):
        closes=[b['c'] for b in bars]; out=[]; inpos=False; e=None
        for i,b in enumerate(bars):
            m=sma(closes,i,20)
            if m is None: continue
            sd=st.pstdev(closes[i-19:i+1]); up=m+2*sd
            if not inpos and b['c']>up:
                if i+1<len(bars):
                    e=dict(entry=bars[i+1]['date'], px=bars[i+1]['o']); inpos=True
            elif inpos and b['c']<m:
                out.append(dict(entry=e['entry'], exit=b['date'], gross=100*(b['c']-e['px'])/e['px']))
                inpos=False
        if inpos: out.append(dict(entry=e['entry'], exit=bars[-1]['date'], gross=0.0, open=True, px=e['px']))
        return out
    return gen

def bench_seasonality(bars_spy):
    """R2_best_six_months: long 6 ETFs Nov-Apr (SPY proxy here), enter open first Nov session."""
    def gen(bars):
        out=[]; inpos=False; e=None
        months=[b['date'].month for b in bars]
        for i,b in enumerate(bars):
            m=b['date'].month
            active = m==11 or (1<=m<=4)
            if active and not inpos:
                if (m>6 or m==11) and (i>0 and not (bars[i-1]['date'].month==11 or 1<=bars[i-1]['date'].month<=4)):
                    e=dict(entry=b['date'],px=b['o']); inpos=True
            elif not active and inpos:
                out.append(dict(entry=e['entry'],exit=b['date'],gross=100*(b['o']-e['px'])/e['px'])); inpos=False
        if inpos: out.append(dict(entry=e['entry'],exit=bars[-1]['date'],gross=100*(bars[-1]['c']-e['px'])/e['px'],open=True))
        return out
    return gen

def donch20_sig(bars, cl, i):
    return i >= 20 and bars[i]['c'] > max(x['h'] for x in bars[i-20:i])

def bench_vxx_contango(bars_vxx, bars_vix, bars_vix3m):
    """OPTIONS_VXX_CONTANGO_TREND: short VXX when VIX<VIX3M and VXX<20d SMA, 10d hold."""
    out=[]
    vix={b['date']:b['c'] for b in bars_vix}; v3={b['date']:b['c'] for b in bars_vix3m}
    closes=[b['c'] for b in bars_vxx]
    inpos=False; e=None
    for i,b in enumerate(bars_vxx):
        d=b['date']; m=sma(closes,i,20)
        if m is None or d not in vix or d not in v3: continue
        cond = vix[d] < v3[d] and b['c'] < m
        if not inpos and cond and i+1<len(bars_vxx):
            e=dict(entry=bars_vxx[i+1]['date'], px=bars_vxx[i+1]['o']); inpos=True
        elif inpos:
            if b['date'] >= e['entry']:
                # 10-session hold
                idx=[x['date'] for x in bars_vxx].index(e['entry'])
                if i >= idx+10 or not cond:
                    out.append(dict(entry=e['entry'], exit=b['date'], gross=-100*(b['c']-e['px'])/e['px'])); inpos=False
    return out

# ============================================================ CHALLENGERS (pre-registered)
def ch_bond_trend_curve(bars_tlt, curve):
    """CH-BOND-1: long TLT when TLT>200d SMA AND T10Y2Y rose over prior 20 sessions; 60d time exit; 8 bps."""
    dates=[b['date'] for b in bars_tlt]; closes=[b['c'] for b in bars_tlt]
    cv=[curve.get(d) for d in dates]
    out=[]; i=0
    while i < len(bars_tlt)-1:
        m=sma(closes,i,200)
        c2 = cv[i] is not None and cv[max(0,i-20)] is not None and cv[i]>cv[max(0,i-20)]
        if m is not None and closes[i]>m and c2:
            e=bars_tlt[i+1]; jj=min(i+1+60,len(bars_tlt)-1)
            out.append(dict(entry=e['date'],exit=bars_tlt[jj]['date'],gross=100*(bars_tlt[jj]['c']-e['o'])/e['o']))
            i=jj+1
        else: i+=1
    return out

def ch_fx_tsmom(bars_map):
    """CH-FX-1: monthly 12m time-series momentum on 7 majors; long top-2 positive, short bottom-2 negative (top only if <2 positive). 4 bps."""
    syms=list(bars_map)
    # build common dates
    date_sets=[set(b['date'] for b in bars_map[s]) for s in syms]
    common=sorted(set.intersection(*date_sets))
    px={s:{b['date']:b['c'] for b in bars_map[s]} for s in syms}
    # month ends
    me=[]
    for i,d in enumerate(common):
        if i+1>=len(common) or common[i+1].month!=d.month: me.append(d)
    out=[]
    for d in me:
        idx=common.index(d)
        if idx<252: continue
        mom={s:100*(px[s][d]/px[s][common[idx-252]]-1) for s in syms if common[idx-252] in px[s]}
        if len(mom)<7: continue
        ranked=sorted(mom.items(), key=lambda x:-x[1])
        longs=[s for s,v in ranked if v>0][:2]
        shorts=[s for s,v in ranked if v<0][-2:]
        nxt=common[common.index(d)+1] if common.index(d)+1<len(common) else None
        if nxt is None: continue
        for s in longs:
            out.append(dict(sym=s,entry=px[s][nxt] and nxt, px0=px[s][nxt], sgn=1))
        for s in shorts:
            out.append(dict(sym=s,entry=nxt, px0=px[s][nxt], sgn=-1))
    # close at next month end
    res=[]
    for k,t in enumerate(out):
        if k+1>=len(out) or out[k+1]['entry']!=t['entry']:
            pass
    # simpler: hold to next month-end print
    res=[]
    for k,t in enumerate(out):
        j=common.index(t['entry'])+1
        while j<len(common)-1 and common[j+1].month==common[j].month: j+=1
        s=t['sym']; ex=common[j]
        g=t['sgn']*100*(px[s][ex]/t['px0']-1)
        res.append(dict(sym=s,entry=t['entry'],exit=ex,gross=g))
    return res

def ch_meme_gated(bars_map):
    """CH-MEME-1: DOGE/BTC ratio > its 10d SMA AND BTC > BTC 200d SMA -> long DOGE 10d. 40 bps. (R13 variation: risk-gated ratio momentum, no sub-tick artifacts.)"""
    doge=bars_map['DOGE-USD']; btc=bars_map['BTC-USD']
    bmap={b['date']:b for b in btc}
    ratio=[]; i=0
    res=[]
    bclose=[b['c'] for b in btc]
    inpos=False; e=None
    for i,b in enumerate(doge):
        d=b['date']
        if d not in bmap: continue
        r=b['c']/bmap[d]['c']; ratio.append(r)
        m10=sum(ratio[-10:])/10 if len(ratio)>=10 else None
        j=[k for k,x in enumerate(btc) if x['date']==d][0]
        b200=sma(bclose,j,200)
        if not inpos and m10 is not None and r>m10 and b200 and bmap[d]['c']>b200:
            if i+1<len(doge): e=dict(entry=doge[i+1]['date'],px=doge[i+1]['o']); inpos=True
        elif inpos:
            ii=[k for k,x in enumerate(doge) if x['date']==e['entry']][0]
            if i>=ii+10:
                res.append(dict(entry=e['entry'],exit=b['date'],gross=100*(b['c']-e['px'])/e['px'])); inpos=False
    if inpos: res.append(dict(entry=e['entry'],exit=doge[-1]['date'],gross=100*(doge[-1]['c']-e['px'])/e['px'],open=True,px=e['px']))
    return res

def ch_penny_seasonal_gated(bars_map, gated=True):
    """PC-09 (Dec last-5 long <$3, exit last Jan), optionally GATED on SPY>SMA200. 30 bps."""
    spy=load_ohlc('SPY'); sclose=[b['c'] for b in spy]
    sdates={b['date']:k for k,b in enumerate(spy)}
    res=[]
    for sym,bars in bars_map.items():
        for i,b in enumerate(bars):
            d=b['date']
            if d.month==12 and d.day>=24:
                if gated:
                    k=sdates.get(d)
                    if k is None: continue
                    gate=sma(sclose,k,200)
                    if not gate or spy[k]['c']<=gate: continue
                if i+1<len(bars) and bars[i+1]['o']<3:
                    # exit: last trading day of Jan next year
                    exit_bar=None
                    for x in bars[i+1:]:
                        if x['date'].year==d.year+1 and x['date'].month==1: exit_bar=x
                        elif x['date'].year>d.year+1: break
                    if exit_bar:
                        res.append(dict(sym=sym,entry=bars[i+1]['date'],exit=exit_bar['date'],
                                        gross=100*(exit_bar['c']-bars[i+1]['o'])/bars[i+1]['o']))
    return res

def ch_vxx_backwardation_fade(bars_vxx, bars_vix, bars_vix3m):
    """CH-OPT-1: long VXX when VIX>VIX3M (backwardation=stress) AND VXX<20d SMA (bounce after spike), 10d hold. Long-only VXX. 10 bps."""
    vix={b['date']:b['c'] for b in bars_vix}; v3={b['date']:b['c'] for b in bars_vix3m}
    closes=[b['c'] for b in bars_vxx]
    inpos=False; e=None; res=[]
    for i,b in enumerate(bars_vxx):
        d=b['date']; m=sma(closes,i,20)
        if m is None or d not in vix or d not in v3: continue
        cond = vix[d]>v3[d] and b['c']<m
        if not inpos and cond and i+1<len(bars_vxx):
            e=dict(entry=bars_vxx[i+1]['date'],px=bars_vxx[i+1]['o']); inpos=True
        elif inpos:
            idx=[x['date'] for x in bars_vxx].index(e['entry'])
            if i>=idx+10:
                res.append(dict(entry=e['entry'],exit=b['date'],gross=100*(b['c']-e['px'])/e['px'])); inpos=False
    return res

def ch_equity_seasonal_macro(bars_spy, bars_tlt):
    """CH-EQ-1: R2 seasonality (Nov-Apr long) but FLAT when TLT < TLT 50d SMA (credit/deflation stress). 30 bps."""
    closes_tlt=[b['c'] for b in bars_tlt]
    tmap={b['date']:k for k,b in enumerate(bars_tlt)}
    out=[]; inpos=False; e=None
    for i,b in enumerate(bars_spy):
        m=b['date'].month
        k=tmap.get(b['date'])
        gate = (k is not None and sma(closes_tlt,k,50) is not None and bars_tlt[k]['c']>=sma(closes_tlt,k,50))
        active=(m==11 or 1<=m<=4) and gate
        if active and not inpos:
            prev_m = bars_spy[i-1]['date'].month if i>0 else None
            if not (prev_m==11 or (prev_m is not None and 1<=prev_m<=4)):
                e=dict(entry=b['date'],px=b['o']); inpos=True
        elif not active and inpos:
            out.append(dict(entry=e['entry'],exit=b['date'],gross=100*(b['o']-e['px'])/e['px'])); inpos=False
    if inpos: out.append(dict(entry=e['entry'],exit=bars_spy[-1]['date'],gross=100*(bars_spy[-1]['c']-e['px'])/e['px'],open=True,px=e['px']))
    return out

def ch_crypto_bb_atr(bars_map):
    """CH-CRYPTO-1: CRYPTO_BB_BREAKOUT + hard 3xATR(14) stop + 20d time cap (tail control). 40 bps."""
    res=[]
    for s,bars in bars_map.items():
        closes=[b['c'] for b in bars]
        inpos=False; e=None; stop=None
        for i,b in enumerate(bars):
            m=sma(closes,i,20)
            if m is None: continue
            sd=st.pstdev(closes[i-19:i+1]); up=m+2*sd
            if not inpos and b['c']>up and i+1<len(bars):
                e=dict(entry=bars[i+1]['date'],px=bars[i+1]['o'])
                a=atr(bars,i,14); stop=e['px']-3*a
                inpos=True
            elif inpos:
                if b['l']<=stop:
                    res.append(dict(sym=s,entry=e['entry'],exit=b['date'],gross=100*(stop-e['px'])/e['px'])); inpos=False
                elif b['c']<m:
                    res.append(dict(sym=s,entry=e['entry'],exit=b['date'],gross=100*(b['c']-e['px'])/e['px'])); inpos=False
                else:
                    idx=[x['date'] for x in bars].index(e['entry'])
                    if i>=idx+20:
                        res.append(dict(sym=s,entry=e['entry'],exit=b['date'],gross=100*(b['c']-e['px'])/e['px'])); inpos=False
    return res

def ch_fx_zfade_extended(bars_map):
    """CH-FX-2: HERMES-02 z-score fade vs 200d SMA (|z|>1, exit |z|<0.5) over FULL history of cached majors (fills the 2025-only HERMES-02 gap). 3 bps."""
    res=[]
    for s,bars in bars_map.items():
        closes=[b['c'] for b in bars]
        inpos=None; e=None
        for i,b in enumerate(bars):
            m=sma(closes,i,200)
            if m is None: continue
            sd=st.pstdev(closes[i-199:i+1])
            if sd==0: continue
            z=(b['c']-m)/sd
            if inpos is None and abs(z)>1 and i+1<len(bars):
                side=1 if z<-1 else -1
                e=dict(entry=bars[i+1]['date'],px=bars[i+1]['o'],side=side); inpos=True
                ei=i+1
            elif inpos is not None:
                if abs(z)<0.5 and i>ei:
                    g=e['side']*100*(b['c']-e['px'])/e['px']
                    res.append(dict(sym=s,entry=e['entry'],exit=b['date'],gross=g)); inpos=False
    return res

# ============================================================ MAIN
def main():
    print("loading data...")
    spy=load_ohlc('SPY'); tlt=load_ohlc('TLT')
    vxx=load_ohlc('VXX'); vix=load_ohlc('VIX'); v3=load_ohlc('VIX3M')
    curve=load_fred('T10Y2Y')
    crypto={s:load_ohlc(s) for s in ['BTC-USD','ETH-USD','SOL-USD','LTC-USD','XRP-USD','BNB-USD']}
    fxmaj={s:load_ohlc(s) for s in ['EURUSD=X','GBPUSD=X','USDJPY=X','AUDUSD=X','USDCAD=X','NZDUSD=X','USDCHF=X']}
    fut={s:load_ohlc(s) for s in ['GC_F','SI_F','CL_F','HG_F','NG_F']}
    doge={'DOGE-USD':load_ohlc('DOGE-USD'),'BTC-USD':crypto['BTC-USD']}
    import glob
    def load_ohlc_penny(p):
        out=[]
        with open(p) as f:
            for row in csv.DictReader(f):
                k={kk.lower():vv for kk,vv in row.items()}
                try:
                    d=datetime.strptime(k['date'][:10],'%Y-%m-%d').date()
                    out.append(dict(date=d,o=float(k['open']),h=float(k['high']),l=float(k['low']),c=float(k['close'])))
                except Exception: pass
        out.sort(key=lambda r:r['date']); return out
    penny={}
    for p in glob.glob(os.path.join(ROOT,'data/cache/penny/*_1d_5y.csv')):
        sym=os.path.basename(p).split('_')[0]
        rows=load_ohlc_penny(p)
        if rows: penny[sym]=rows

    results=[]
    def report(name, cls, cost, trades):
        for t in trades: t.setdefault('net', t['gross']-cost/100.0)
        nets=[t['net'] for t in trades if not t.get('open')]
        nets_oos=[t['net'] for t in trades if not t.get('open') and t['entry']>=date(2025,1,1)]
        ts_all = tstat(nets)
        ts_oos = tstat(nets_oos)
        results.append(dict(name=name,cls=cls,cost=cost,n=len(nets),
                            mean=round(st.mean(nets),3) if nets else None,
                            t=round(ts_all,2) if ts_all is not None else None,
                            wr=round(100*sum(1 for x in nets if x>0)/len(nets),1) if nets else None,
                            oos_n=len(nets_oos), oos_mean=round(st.mean(nets_oos),3) if nets_oos else None,
                            oos_t=round(ts_oos,2) if ts_oos is not None else None))

    # --- benchmarks reproduced
    report('BM CRYPTO_BB_BREAKOUT','CRYPTO',40, multi(crypto, bench_crypto_bb(crypto)))
    report('BM R2_seasonality(SPY)','EQUITY',30, bench_seasonality(spy)(spy))
    report('BM HERMES-N04 donch fut','FUTURES',10, multi(fut, lambda b: ls(b, donch20_sig, 40, 2.0)))
    report('BM VXX contango','OPTIONS',10, bench_vxx_contango(vxx,vix,v3))
    report('BM TLT trend (BOND best)','BOND',8, ls(tlt, lambda bars,cl,i: sma(cl,i,200) is not None and cl[i]>sma(cl,i,200), 60, 0))
    # --- challengers
    report('CH-BOND-1 trend+curve','BOND',8, ch_bond_trend_curve(tlt, curve))
    report('CH-FX-1 tsmom12','FOREX',4, ch_fx_tsmom(fxmaj))
    report('CH-FX-2 zfade-fullhist','FOREX',3, ch_fx_zfade_extended(fxmaj))
    report('CH-MEME-1 doge/btc gated','MEMECOIN',40, ch_meme_gated(doge))
    report('BM PC-09 ungated','PENNY',30, ch_penny_seasonal_gated(penny, gated=False))
    report('CH-PENNY-1 gated seasonal','PENNY',30, ch_penny_seasonal_gated(penny, gated=True))
    report('CH-OPT-1 vxx bwd fade','OPTIONS',10, ch_vxx_backwardation_fade(vxx,vix,v3))
    report('CH-EQ-1 seasonal+TLTgate','EQUITY',30, ch_equity_seasonal_macro(spy,tlt))
    report('CH-CRYPTO-1 bb+atr stop','CRYPTO',40, ch_crypto_bb_atr(crypto))

    print(f"\n{'name':<32}{'class':<11}{'n':>6}{'mean':>9}{'t':>7}{'wr':>7}{'oosn':>7}{'oosmean':>9}{'oost':>7}")
    for r in sorted(results, key=lambda x:(x['cls'], -(x['mean'] if x['mean'] is not None else -999))):
        print(f"{r['name']:<32}{r['cls']:<11}{r['n']:>6}{str(r['mean']):>9}{str(r['t']):>7}{str(r['wr']):>7}{r['oos_n']:>7}{str(r['oos_mean']):>9}{str(r['oos_t']):>7}")
    import json
    json.dump(results, open(os.path.join(os.path.dirname(__file__),'challenge_results.json'),'w'), indent=1, default=str)
    print("\nsaved challenge_results.json")

if __name__=='__main__':
    main()
