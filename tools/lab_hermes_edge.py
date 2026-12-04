#!/usr/bin/env python3
"""Hermes edge lab — round 1.

Candidates mechanically distinct from the existing 223 hub rows. Conventions:
  - signal evaluated on close of day t; entry at open of day t+1 (no lookahead)
  - bracket exits evaluated intrabar with high/low; tie_break = stop_first
  - costs stated per class in bps round trip
  - IS/OOS split at 2019-01-01 (hub convention)
  - t = mean / (sd/sqrt(n)); PF = gross wins / gross losses
  - benchmark = buy-and-hold of the class baseline over the same window

PAPER ONLY. Not investment advice.
"""
from __future__ import annotations
import json, math, os, sys
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
FRED = os.path.join(REPO, "data", "cache", "fred")
ROLL = os.path.join(REPO, "data", "cache", "futures_roll")

OOS_CUT = "2019-01-01"

def load_daily(sym: str) -> pd.DataFrame:
    p = os.path.join(HUB, f"{sym}_1d.csv")
    df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[["open", "high", "low", "close", "volume"]].astype(float)
    return df

def load_fred(series: str) -> pd.Series:
    p = os.path.join(FRED, f"{series}.csv")
    df = pd.read_csv(p)
    s = pd.to_datetime(df["observation_date"])
    return pd.Series(df[series].astype(float).values, index=s).sort_index()

def load_roll(sym: str, path: str = None) -> pd.DataFrame:
    p = path or os.path.join(ROLL, f"{sym}_CONT_1d.csv")
    df = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df.rename(columns=str.title)[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    df.columns = ["open", "high", "low", "close", "volume"]
    return df

def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()

def rvolf(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)

def run_bracket(df, sig: pd.Series, side: str, cost_bps: float, hold: int,
                atr_mult: float | None = None, name: str = "") -> list[dict]:
    """sig: boolean series, True on signal day (close t). Enter open t+1.
    Exit: ATR stop (if atr_mult) / time at close of t+hold / signal-flip handled by caller."""
    a = atr(df)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, in_pos = [], False
    i0 = df.index.get_loc(sig.index[0]) if len(sig) else 0
    sig_set = set(sig[sig].index)
    pos = None
    for i in range(1, len(df)):
        t = df.index[i - 1]          # signal day (close known)
        if pos is None and t in sig_set:
            e_px = o.iloc[i]
            stop = e_px - atr_mult * a.iloc[i - 1] if (atr_mult and side == "LONG") else None
            pos = dict(entry_i=i, entry_ts=df.index[i], entry_px=float(e_px),
                       stop=stop, side=side, atr=float(a.iloc[i - 1]) if not math.isnan(a.iloc[i - 1]) else None)
            continue
        if pos is None:
            continue
        # in position on bar i
        if pos["side"] == "LONG":
            hit_stop = pos["stop"] is not None and l.iloc[i] <= pos["stop"]
            exit_i, reason, px = None, None, None
            if hit_stop:
                exit_i, reason, px = i, "STOP", pos["stop"]
            elif i >= pos["entry_i"] + hold:
                exit_i, reason, px = i, "TIME", c.iloc[i]
        else:  # SHORT
            hit_stop = pos["stop"] is not None and h.iloc[i] >= pos["stop"]
            exit_i, reason, px = None, None, None
            if hit_stop:
                exit_i, reason, px = i, "STOP", pos["stop"]
            elif i >= pos["entry_i"] + hold:
                exit_i, reason, px = i, "TIME", c.iloc[i]
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["entry_px"] - 1) * 100
            trades.append(dict(symbol=name or "X", side=pos["side"],
                               entry_ts=str(pos["entry_ts"].date()), entry_px=round(pos["entry_px"], 6),
                               exit_ts=str(df.index[exit_i].date()), exit_px=round(float(px), 6),
                               exit_reason=reason, cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4)))
            pos = None
    return trades

def stats(trades: list[dict], label: str = "") -> dict:
    if not trades:
        return {"n": 0}
    nets = np.array([t["net_pct"] for t in trades])
    wins = nets[nets > 0]; losses = nets[nets <= 0]
    n = len(nets)
    mean = float(nets.mean())
    sd = float(nets.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd > 0 else 0.0
    pf = float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")
    eq = np.cumprod(1 + nets / 100)
    peak = np.maximum.accumulate(eq)
    mdd = float(((eq - peak) / peak).min() * 100)
    ann = (eq[-1] ** (252 / n) - 1) * 100
    # IS/OOS by entry_ts
    is_tr = [t for t in trades if t["entry_ts"] < OOS_CUT]
    oos_tr = [t for t in trades if t["entry_ts"] >= OOS_CUT]
    def sub(x):
        if not x: return {"n": 0}
        m = float(np.mean([t["net_pct"] for t in x])); s = float(np.std([t["net_pct"] for t in x], ddof=1)) if len(x) > 1 else 0.0
        return {"n": len(x), "mean": round(m, 3), "t": round(m / (s / math.sqrt(len(x))), 2) if s > 0 else None}
    return dict(n=n, mean=round(mean, 3), t=round(t, 2), pf=round(pf, 2),
                winrate=round(100 * len(wins) / n, 1), mdd=round(mdd, 1),
                ann_pct=round(ann, 1), wr=round(100 * len(wins) / n, 1),
                IS=sub(is_tr), OOS=sub(oos_tr),
                window=f"{trades[0]['entry_ts']} to {trades[-1]['exit_ts']}",
                gross_mean=round(float(np.mean([t['gross_pct'] for t in trades])), 3))

def bench(bdf: pd.DataFrame, start: str, end: str) -> dict:
    w = bdf.loc[(bdf.index >= start) & (bdf.index <= end)]
    if len(w) < 2: return {}
    r = (w["close"].iloc[-1] / w["close"].iloc[0] - 1)
    years = (w.index[-1] - w.index[0]).days / 365.25
    ann = ((1 + r) ** (1 / years) - 1) * 100 if years > 0.05 else r * 100
    return {"total_pct": round(r * 100, 1), "ann_pct": round(ann, 1)}

R = {}

# ---------- N01 CRYPTO: drawdown-reclaim (dd15 -> reclaim prior high, h10, 2xATR) ----------
print("N01 crypto dd_reclaim ...")
tr = []
for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
    df = load_daily(sym)
    hh20 = df["high"].rolling(20).max()
    dd15 = df["close"] <= 0.85 * hh20.shift(1)
    reclaim = (df["close"] > df["high"].shift(1)) & dd15
    tr += run_bracket(df, reclaim, "LONG", 20, 10, 2.0, name=sym)
R["N01"] = stats(tr)
R["N01"]["trades"] = tr
R["N01"]["bench"] = bench(load_daily("BTC-USD"), R["N01"]["window"].split(" to ")[0], R["N01"]["window"].split(" to ")[1])

# ---------- N02 FOREX: broad USD momentum (7-pair DXY proxy, 20d, 10d hold) ----------
print("N02 forex broad_usd_momentum ...")
fx = {s: load_daily(s) for s in ["EURUSD=X", "GBPUSD=X", "AUDUSD=X", "NZDUSD=X", "USDCAD=X", "USDJPY=X", "USDCHF=X"]}
# D proxy: USD per unit of foreign for majors; USDCAD/USDJPY/USDCHF already USD-based
dxy = pd.concat([fx["EURUSD=X"]["close"].pct_change().mul(-1),
                 fx["GBPUSD=X"]["close"].pct_change().mul(-1),
                 fx["AUDUSD=X"]["close"].pct_change().mul(-1),
                 fx["NZDUSD=X"]["close"].pct_change().mul(-1),
                 fx["USDCAD=X"]["close"].pct_change(),
                 fx["USDJPY=X"]["close"].pct_change(),
                 fx["USDCHF=X"]["close"].pct_change()], axis=1).mean(axis=1).dropna()
dlevel = (1 + dxy).cumprod()
mom = dlevel / dlevel.shift(20) - 1
# universe for positions: long USD = short EURUSD,GBPUSD,AUDUSD,NZDUSD ; short USD = long them
tr = []
shared_idx = None
for s, df in fx.items():
    if s in ("USDCAD=X", "USDJPY=X", "USDCHF=X"):
        continue  # use the four majors only for positions
    m = mom.reindex(df.index).ffill()
    thr = 0.004
    sig_long_usd = (m > thr)      # short the pair
    sig_short_usd = (m < -thr)    # long the pair
    tr += run_bracket(df, sig_long_usd, "SHORT", 10, 10, None, name=s)
    tr += run_bracket(df, sig_short_usd, "LONG", 10, 10, None, name=s)
R["N02"] = stats(tr)
R["N02"]["trades"] = tr

# ---------- N03 BOND: yield-trend duration ladder (DGS10 10d change; TLT/SHY, 20d) ----------
print("N03 bond yield_trend_ladder ...")
y10 = load_fred("DGS10")
tlf = load_daily("TLT"); shyf = load_daily("SHY")
y10d = y10.reindex(tlf.index).ffill()
dy10 = (y10d - y10d.shift(10)) * 100  # bps
sig_tlt = (dy10 < -8) & (tlf["close"] > sma(tlf["close"], 50))
sig_shy = (dy10 > 8)
tr = run_bracket(tlf, sig_tlt, "LONG", 5, 20, None, name="TLT")
tr += run_bracket(shyf, sig_shy, "LONG", 5, 20, None, name="SHY")
R["N03"] = stats(tr)
R["N03"]["trades"] = tr
R["N03"]["bench"] = bench(load_daily("TLT"), R["N03"]["window"].split(" to ")[0], R["N03"]["window"].split(" to ")[1])

# ---------- N04 FUTURES: commodity momentum rank top-2 (63d skip 21, 21d rebal, 2xATR) ----------
print("N04 futures xcomm_mom_rank ...")
roll_syms = ["CL", "GC", "HG", "NG"]
rdfs = {s: load_roll(s) for s in roll_syms}
rdfs["SI"] = load_daily("SI_F")
common = None
for s in rdfs.values():
    common = s.index if common is None else common.intersection(s.index)
rdfs = {s: d.loc[common] for s, d in rdfs.items()}
# rebalance grid
rebal = common[::21]
active = {}  # sym -> pos dict
pending = []  # (rebal_idx, rank list)
tr = []
atr_cache = {s: atr(d) for s, d in rdfs.items()}
mom_rank = []
for ri in range(0, len(common) - 21, 21):
    t = common[ri]
    pos_at = ri
    mom = {s: (rdfs[s]["close"].iloc[pos_at - 21] / rdfs[s]["close"].iloc[pos_at - 63] - 1)
           for s in rdfs if pos_at - 63 >= 0 and not math.isnan(rdfs[s]["close"].iloc[pos_at - 63])}
    ranked = sorted(mom.items(), key=lambda kv: -kv[1])[:2]
    # enter at open of t+1
    for s, m in ranked:
        d = rdfs[s]
        e_px = d["open"].iloc[pos_at + 1]
        st = e_px - 2.0 * atr_cache[s].iloc[pos_at]
        # walk forward until stop or rebalance close (common[ri+21]-1)
        exit_i, reason, px = None, None, None
        end_i = min(pos_at + 21, len(d) - 1)
        for i in range(pos_at + 1, end_i + 1):
            if d["low"].iloc[i] <= st:
                exit_i, reason, px = i, "STOP", st
                break
        if exit_i is None:
            exit_i, reason, px = end_i, "TIME", d["close"].iloc[end_i]
        gross = (px / e_px - 1) * 100
        tr.append(dict(symbol=s + "=F", side="LONG",
                       entry_ts=str(d.index[pos_at + 1].date()), entry_px=round(float(e_px), 4),
                       exit_ts=str(d.index[exit_i].date()), exit_px=round(float(px), 4),
                       exit_reason=reason, cost_bps_rt=10,
                       gross_pct=round(gross, 4), net_pct=round(gross - 1.0, 4)))
R["N04"] = stats(tr)
R["N04"]["trades"] = tr

# ---------- N05 MEMECOIN: DOGE/BTC relative-value breakout, BTC>SMA100 regime, h10 2xATR ----------
print("N05 memecoin doge_btc_rel_value ...")
doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
r = (doge["close"] / btc["close"].reindex(doge.index).ffill())
sig = (r > r.rolling(20).max().shift(1)) & (btc["close"].reindex(doge.index).ffill() > sma(btc["close"].reindex(doge.index).ffill(), 100))
tr = run_bracket(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
R["N05"] = stats(tr)
R["N05"]["trades"] = tr
R["N05"]["bench"] = bench(load_daily("BTC-USD"), R["N05"]["window"].split(" to ")[0], R["N05"]["window"].split(" to ")[1]) if tr else {}

# ---------- N06 ETF: 3-1 momentum top-3 (63d skip 21, monthly, 2xATR stop) ----------
print("N06 etf mom31_top3 ...")
etfs = {s: load_daily(s) for s in ["SPY", "QQQ", "IWM", "GLD", "TLT", "HYG"]}
ecidx = None
for d in etfs.values():
    ecidx = d.index if ecidx is None else ecidx.intersection(d.index)
etfs = {s: d.loc[ecidx.intersection(d.index)] for s, d in etfs.items()}
atr_e = {s: atr(d) for s, d in etfs.items()}
tr = []
for ri in range(63, len(ecidx) - 21, 21):
    t = ecidx[ri]
    mom = {s: (etfs[s]["close"].iloc[ri - 21] / etfs[s]["close"].iloc[ri - 63] - 1) for s in etfs}
    ranked = sorted(mom.items(), key=lambda kv: -kv[1])[:3]
    if all(m < 0 for _, m in ranked):
        continue  # defensive: stay flat
    for s, m in ranked:
        d = etfs[s]
        e_px = d["open"].iloc[ri + 1]
        st = e_px - 2.0 * atr_e[s].iloc[ri]
        exit_i, reason, px = None, None, None
        end_i = min(ri + 21, len(d) - 1)
        for i in range(ri + 1, end_i + 1):
            if d["low"].iloc[i] <= st:
                exit_i, reason, px = i, "STOP", st
                break
        if exit_i is None:
            exit_i, reason, px = end_i, "TIME", d["close"].iloc[end_i]
        gross = (px / e_px - 1) * 100
        tr.append(dict(symbol=s, side="LONG",
                       entry_ts=str(d.index[ri + 1].date()), entry_px=round(float(e_px), 4),
                       exit_ts=str(d.index[exit_i].date()), exit_px=round(float(px), 4),
                       exit_reason=reason, cost_bps_rt=5,
                       gross_pct=round(gross, 4), net_pct=round(gross - 0.5, 4)))
R["N06"] = stats(tr)
R["N06"]["trades"] = tr
R["N06"]["bench"] = bench(load_daily("SPY"), R["N06"]["window"].split(" to ")[0], R["N06"]["window"].split(" to ")[1]) if tr else {}

# ---------- N07 EQUITY: vol-squeeze trend (20d RV < 30th pct 1y, close>SMA100, exit SMA50 or 20d) ----------
print("N07 equity vol_squeeze_trend ...")
tr = []
for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
    df = load_daily(sym)
    rv20 = rvolf(df, 20)
    thr = rv20.rolling(252).quantile(0.30)
    sig = (rv20 < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
    # exit: close < SMA50 or time 20d — implement via run_bracket TIME then post-check
    tr += run_bracket(df, sig, "LONG", 5, 20, None, name=sym)
R["N07"] = stats(tr)
R["N07"]["trades"] = tr
R["N07"]["bench"] = bench(load_daily("SPY"), R["N07"]["window"].split(" to ")[0], R["N07"]["window"].split(" to ")[1]) if tr else {}

# ---------- N08 COMMODITY: cross-commodity momentum rank top-2 (GLD,GC,SI,HG,CL,NG,PL) ----------
print("N08 commodity xcomm_mom_rank ...")
c_syms = {"GLD": load_daily("GLD"), "GC": load_roll("GC"), "SI": load_daily("SI_F"),
          "HG": load_roll("HG"), "CL": load_roll("CL"), "NG": load_roll("NG"),
          "PL": load_roll("PL", os.path.join(REPO, "data", "cache", "longpanel", "PL_F_1d.csv"))}
cc = None
for d in c_syms.values():
    cc = d.index if cc is None else cc.intersection(d.index)
cc = cc[cc >= "2005-01-01"]
c_syms = {s: d.loc[d.index.isin(cc)] for s, d in c_syms.items()}
atr_c = {s: atr(d) for s, d in c_syms.items()}
tr = []
for ri in range(63, len(cc) - 21, 21):
    mom = {}
    for s, d in c_syms.items():
        sub = d.iloc[:ri + 1]
        if len(sub) < 64: continue
        mom[s] = sub["close"].iloc[-21] / sub["close"].iloc[-63] - 1
    if len(mom) < 2: continue
    ranked = sorted(mom.items(), key=lambda kv: -kv[1])[:2]
    for s, m in ranked:
        d = c_syms[s]
        i0 = d.index.get_loc(cc[ri])
        e_px = d["open"].iloc[i0 + 1]
        st = e_px - 2.0 * atr_c[s].iloc[i0]
        exit_i, reason, px = None, None, None
        end_i = min(i0 + 21, len(d) - 1)
        for i in range(i0 + 1, end_i + 1):
            if d["low"].iloc[i] <= st:
                exit_i, reason, px = i, "STOP", st
                break
        if exit_i is None:
            exit_i, reason, px = end_i, "TIME", d["close"].iloc[end_i]
        gross = (px / e_px - 1) * 100
        tr.append(dict(symbol=s + ("=F" if s != "GLD" else ""), side="LONG",
                       entry_ts=str(d.index[i0 + 1].date()), entry_px=round(float(e_px), 4),
                       exit_ts=str(d.index[exit_i].date()), exit_px=round(float(px), 4),
                       exit_reason=reason, cost_bps_rt=10,
                       gross_pct=round(gross, 4), net_pct=round(gross - 1.0, 4)))
R["N08"] = stats(tr)
R["N08"]["trades"] = tr
R["N08"]["bench"] = bench(load_daily("GLD"), R["N08"]["window"].split(" to ")[0], R["N08"]["window"].split(" to ")[1]) if tr else {}

# ---------- N09 OPTIONS: VIX panic-spike reversion via VXX (1d ret > 12%, h5, VIX<SMA20 exit) ----------
print("N09 options vix_spike_reversion ...")
vix = load_daily("VIX"); vxx = load_daily("VXX")
v1 = vix["close"].reindex(vxx.index).ffill()
vr1 = v1 / v1.shift(1) - 1
vma20 = sma(v1, 20)
tr, pos = [], None
for i in range(1, len(vxx)):
    t = vxx.index[i - 1]
    if pos is None and not math.isnan(vr1.iloc[i - 1]) and vr1.iloc[i - 1] > 0.12 and v1.iloc[i - 1] > vma20.iloc[i - 1]:
        pos = dict(ei=i, epx=vxx["open"].iloc[i])
        continue
    if pos is None:
        continue
    exit_i, reason, px = None, None, None
    if i >= pos["ei"] + 5 or v1.iloc[i - 1] < vma20.iloc[i - 1]:
        exit_i, reason, px = i, "TIME" if i >= pos["ei"] + 5 else "REVERSION", vxx["close"].iloc[i]
    if exit_i is not None:
        gross = (px / pos["epx"] - 1) * 100
        tr.append(dict(symbol="VXX", side="LONG",
                       entry_ts=str(vxx.index[pos["ei"]].date()), entry_px=round(float(pos["epx"]), 4),
                       exit_ts=str(vxx.index[exit_i].date()), exit_px=round(float(px), 4),
                       exit_reason=reason, cost_bps_rt=20,
                       gross_pct=round(gross, 4), net_pct=round(gross - 2.0, 4)))
        pos = None
R["N09"] = stats(tr)
R["N09"]["trades"] = tr

# ---------- print summary ----------
print("\n" + "=" * 100)
for k, v in R.items():
    b = v.get("bench", {})
    extra = f" | bench {b.get('ann_pct','?')}%/yr" if b else ""
    print(f"{k}: n={v['n']:>4} mean={v.get('mean','?'):>7} t={v.get('t','?'):>6} PF={v.get('pf','?'):>5} "
          f"wr={v.get('wr','?'):>5} mdd={v.get('mdd','?'):>6} ann={v.get('ann_pct','?'):>7}% "
          f"IS={v.get('IS',{})} OOS={v.get('OOS',{})}{extra}")

out = os.path.join(os.path.dirname(__file__), "lab_hermes_edge_r1.json")
slim = {k: {kk: vv for kk, vv in v.items() if kk != "trades"} for k, v in R.items()}
with open(out, "w") as f:
    json.dump(slim, f, indent=1)
print("\nwrote", out)
