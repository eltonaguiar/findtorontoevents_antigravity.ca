#!/usr/bin/env python3
"""PoC backtests per poc/register.md (registered 17:25Z before running)."""
import warnings, math, json, time
import numpy as np, pandas as pd, yfinance as yf
from scipy.stats import binomtest
warnings.filterwarnings("ignore")

COST1 = {"stocks": 0.0010, "crypto": 0.0020, "fx": 0.0004, "etf": 0.0005}  # one-way
MEGA = ["SPY", "QQQ", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "JPM", "XOM", "PG", "MA"]
CAND_CHEAP = ["ACB", "SOFI", "PLUG", "RIOT", "MARA", "CLSK", "CCOB", "SIRI", "NOK", "SPCE",
              "RIVN", "SKLYR", "UPST", "ARKK" , "BBAI", "IONQ", "RGTX", "QS", "LCID", "NKLA",
              "SMR", "OKLO", "SNOW", "AURA", "RUN", "UMAC", "SBET", "SSLM", "AI", "SERV"]
FXP = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "USDCHF=X"]
ETFS = ["SPY", "QQQ", "IEF", "GLD", "BIL"]

def dl(tk, per="15y"):
    d = yf.download(tk, period=per, interval="1d", auto_adjust=True, progress=False, threads=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    return d.dropna(subset=["Close"])

def rsi(c, n=14):
    r = c.pct_change(); up = r.clip(lower=0).ewm(alpha=1/n, adjust=False).mean()
    dn = (-r.clip(upper=0)).ewm(alpha=1/n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))

def bt(dfc, sig, H, cls, entry_cost_extra=0.0):
    """non-overlapping events: sig bool Series aligned to dfc index; return list of net fwd-H returns."""
    c = dfc["Close"].values; s = sig.reindex(dfc.index).fillna(False).values
    out = []; i = 0; n = len(c)
    rt = 2 * COST1[cls] + entry_cost_extra
    while i < n - H:
        if s[i]:
            out.append(c[i + H] / c[i] - 1 - rt)
            i += H + 1
        else:
            i += 1
    return np.array(out)

def stat(a):
    if len(a) == 0:
        return dict(n=0)
    k = int((a > 0).sum()); m = float(a.mean()); sd = float(a.std(ddof=1)) if len(a) > 1 else np.nan
    t = m / (sd / math.sqrt(len(a))) if sd and sd > 0 else 0.0
    p = float(binomtest(k, len(a), 0.5).pvalue)
    return dict(n=len(a), mean=round(m, 5), hit=round(k / len(a), 3), p=round(p, 4),
                t=round(float(t), 2), cum=round(float(np.prod(1 + a) - 1), 4))

R = {}
print("loading...", flush=True)
mega = {t: dl(t) for t in MEGA}
spy = mega["SPY"]; sma200 = spy["Close"].rolling(200).mean()
up = (spy["Close"] > sma200)

# S1 + S5
for t in [x for x in MEGA if x not in ("SPY", "QQQ")]:
    d = mega[t]; sig = rsi(d["Close"]) < 30
    a = bt(d, sig, 20, "stocks")
    R.setdefault("S1", []).append(a)
    au = a[:]; mask_up = up.reindex(d.index).fillna(False).values
    s2 = sig.copy()
    # split by regime using signal-day mask
    s_up = sig & pd.Series(mask_up, index=d.index)
    s_dn = sig & pd.Series(~mask_up, index=d.index)
    R.setdefault("S5_up", []).append(bt(d, s_up, 20, "stocks"))
    R.setdefault("S5_down", []).append(bt(d, s_dn, 20, "stocks"))
R["S1"] = np.concatenate(R["S1"]); R["S5_up"] = np.concatenate(R["S5_up"]); R["S5_down"] = np.concatenate(R["S5_down"])
print("S1/S5 done", flush=True)

# P1 cheap screening every 21 bars: price<10 and 20d avg dollar-volume>2e6; two sub-signals
cand = {}
for t in CAND_CHEAP:
    try:
        cand[t] = dl(t, "10y")
    except Exception:
        pass
ev_a, ev_b = [], []
for t, d in cand.items():
    c = d["Close"]; dv = (c * d["Volume"] if "Volume" in d else c * 0).rolling(20).mean()
    r5 = c.pct_change(5); m20 = c.pct_change(20)
    base = (c < 10) & (dv > 2e6)
    sigA = base & (r5 < -0.15)                       # P1a crash-bounce H=5
    sigB = base & (m20 > 0.20)                       # P1b runner H=20
    ev_a.append(bt(d, sigA, 5, "stocks")); ev_b.append(bt(d, sigB, 20, "stocks"))
R["P1a"] = np.concatenate([e for e in ev_a if len(e)]) if any(len(e) for e in ev_a) else np.array([])
R["P1b"] = np.concatenate([e for e in ev_b if len(e)]) if any(len(e) for e in ev_b) else np.array([])
print("P1 done", flush=True)

# R3 crypto breakout gated by BTC regime
btc = dl("BTC-USD"); btc_up = (btc["Close"] > btc["Close"].rolling(200).mean())
g, ug = [], []
for t in ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD"]:
    try:
        d = dl(t, "8y")
    except Exception:
        continue
    c = d["Close"]; hi20 = c.rolling(20).max().shift(1)
    sig = (c > hi20) & (c > c.rolling(50).mean())
    m_up = btc_up.reindex(d.index).fillna(False)
    g.append(bt(d, sig & m_up, 20, "crypto")); ug.append(bt(d, sig, 20, "crypto"))
R["R3_gated"] = np.concatenate([e for e in g if len(e)]); R["R3_raw"] = np.concatenate([e for e in ug if len(e)])
print("R3 done", flush=True)

# F1 FX MA cross 20/50, H=20
fxev = []
for t in FXP:
    d = dl(t, "12y")
    c = d["Close"]; f = c.rolling(20).mean(); sl = c.rolling(50).mean()
    cross = (f > sl) & (f.shift() <= sl.shift())
    fxev.append(bt(d, cross, 20, "fx"))
R["F1"] = np.concatenate(fxev)
print("F1 done", flush=True)

# E1 Faber rotation top-2 momentum, monthly rebal
data = {t: dl(t, "15y")["Close"] for t in ETFS}
px = pd.DataFrame(data).dropna()
mom = px.pct_change(210)
rets = px.pct_change(21)
port = []; bench = []
idx = px.index[211:]
prev = None
for i, dt in enumerate(idx):
    m = mom.loc[:dt].iloc[-1]
    elig = m[m > 0].sort_values(ascending=False)
    hold = list(elig.index[:2]) if len(elig) else ["BIL"]
    r = sum(rets.loc[dt, h] for h in hold) / len(hold)
    turnover = 0.0 if prev == tuple(sorted(hold)) else 1.0
    port.append(r - turnover * 2 * COST1["etf"])
    bench.append(rets.loc[dt, "BIL"])
    prev = tuple(sorted(hold))
R["E1"] = np.array(port) - np.array(bench)  # excess vs cash
print("E1 done", flush=True)

out = {}
for k in ("S1", "S5_up", "S5_down", "P1a", "P1b", "R3_gated", "R3_raw", "F1", "E1"):
    out[k] = stat(R[k])
    print(f"{k:9} {out[k]}")
json.dump(out, open("poc_results.json", "w"), indent=1)
print("\nsaved poc_results.json")
