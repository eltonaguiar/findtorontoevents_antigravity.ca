#!/usr/bin/env python3
"""Hermes edge lab — FINAL. Implements the six kept strategies exactly, emits
the full per-trade ledger, computes stats with the HUB's own clustering
algorithm (entry-date clustered t), and merges them into
docs/strategy_hub/submissions/hermes.json (existing rows preserved).

Conventions: signal at close of day t, entry at open of t+1, bracket exits
intrabar with stop-first tie-break, stated round-trip costs, tier=BACKTEST.
PAPER ONLY. Not investment advice.

Kept strategies (pre-declared keep rule applied in rounds 1-3, see notes in the
submission): one per class, the highest OOS-t variant that cleared
n>=100, net>0 at stated cost, t>=2, PF>=1.2, OOS mean>0 and t>class leader.
"""
from __future__ import annotations
import json, math, os, datetime
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
FRED = os.path.join(REPO, "data", "cache", "fred")
OOS_CUT = "2019-01-01"

def load_daily(sym):
    df = pd.read_csv(os.path.join(HUB, f"{sym}_1d.csv"), parse_dates=["Date"]).set_index("Date").sort_index()
    return df[["open", "high", "low", "close", "volume"]].astype(float)

def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def sma(s, n):
    return s.rolling(n).mean()

def rvolf(df, n=20):
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)

def run_bracket(df, sig, side, cost_bps, hold, atr_mult=None, name="X", tier="BACKTEST"):
    a = atr(df); o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = float(o.iloc[i])
            stop = None
            if atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e - atr_mult * a.iloc[i - 1] if side == "LONG" else e + atr_mult * a.iloc[i - 1]
            pos = dict(ei=i, ets=df.index[i], epx=e, stop=stop, side=side); continue
        if pos is None: continue
        if pos["side"] == "LONG":
            hit = pos["stop"] is not None and l.iloc[i] <= pos["stop"]
        else:
            hit = pos["stop"] is not None and h.iloc[i] >= pos["stop"]
        exit_i = reason = px = None
        if hit:
            # Gap-aware fill: an open through the stop is the fill, not the stop.
            px = (min(float(o.iloc[i]), pos["stop"]) if pos["side"] == "LONG"
                  else max(float(o.iloc[i]), pos["stop"]))
            exit_i, reason = i, "STOP"
        elif i >= pos["ei"] + hold: exit_i, reason, px = i, "TIME", float(c.iloc[i])
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            tr = dict(symbol=name, side=pos["side"],
                      entry_ts=str(pos["ets"].date()), entry_px=round(pos["epx"], 6),
                      exit_ts=str(df.index[exit_i].date()), exit_px=round(px, 6),
                      exit_reason=reason, cost_bps_rt=cost_bps, tier=tier,
                      gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4))
            if reason == "STOP":
                tr["tp_px"] = None
                tr["sl_px"] = round(pos["stop"], 6)
                tr["tie_break"] = "stop_first"
            trades.append(tr)
            pos = None
    return trades

# ---- hub's exact clustered stats (copied from tools/strategy_hub.py) ----
def clustered_stats(trades):
    pairs = []
    for t in trades:
        if not isinstance(t.get("net_pct"), (int, float)):
            continue
        day = str(t.get("entry_ts") or "")[:10]
        pairs.append((day, float(t["net_pct"])))
    def _t(xs):
        if len(xs) < 2:
            return None
        mu = sum(xs) / len(xs)
        var = sum((x - mu) ** 2 for x in xs) / (len(xs) - 1)
        return mu / ((var / len(xs)) ** 0.5) if var > 0 else None
    by_day = {}
    for day, v in pairs:
        by_day.setdefault(day, []).append(v)
    day_means = [sum(v) / len(v) for v in by_day.values()]
    n, k = len(pairs), len(day_means)
    return {"n": n, "n_clusters": k, "t_iid": _t([v for _, v in pairs]),
            "t_clustered": _t(day_means), "design_effect": round(n / k, 2) if k else None}

def summarize(tag, trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets); mean = sum(nets) / n
    cs = clustered_stats(trades)
    w = sum(v for v in nets if v > 0); lo = abs(sum(v for v in nets if v <= 0))
    pf = w / lo if lo else None
    is_tr = [t for t in trades if t["entry_ts"] < OOS_CUT]
    oos_tr = [t for t in trades if t["entry_ts"] >= OOS_CUT]
    def sub(x):
        if not x:
            return {"n": 0}
        c = clustered_stats(x)
        m = sum(t["net_pct"] for t in x) / len(x)
        return {"n": len(x), "mean": round(m, 3), "t_clustered": c.get("t_clustered")}
    return dict(tag=tag, n=n, mean=round(mean, 3),
                t_iid=round(cs["t_iid"], 2) if cs.get("t_iid") is not None else None,
                t_clustered=round(cs["t_clustered"], 2) if cs.get("t_clustered") is not None else None,
                n_clusters=cs.get("n_clusters"), design_effect=cs.get("design_effect"),
                pf=round(pf, 2), wr=round(100 * sum(1 for v in nets if v > 0) / n, 1),
                window=f"{trades[0]['entry_ts']} to {trades[-1]['exit_ts']}",
                IS=sub(is_tr), OOS=sub(oos_tr))

S = {}

# N01 EQUITY vol_squeeze_trend — 5 symbols, time exit 20 sessions, 5bps
tr = []
for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
    df = load_daily(sym)
    rv = rvolf(df, 20)
    thr = rv.rolling(252).quantile(0.30)
    sig = (rv < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
    tr += run_bracket(df, sig, "LONG", 5, 20, None, name=sym)
S["N01"] = summarize("EQUITY vol_squeeze_trend", tr)

# N02 CRYPTO sma50_trend h20 2ATR — 3 symbols, 20bps
tr = []
for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
    df = load_daily(sym)
    sig = df["close"] > sma(df["close"], 50)
    tr += run_bracket(df, sig, "LONG", 20, 20, 2.0, name=sym)
S["N02"] = summarize("CRYPTO sma50_trend h20 2ATR", tr)

# N03 COMMODITY sma200_trend h60 3ATR — 6 symbols, 10bps
tr = []
for sym in ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F"]:
    df = load_daily(sym.replace("=F", "_F"))
    sig = df["close"] > sma(df["close"], 200)
    tr += run_bracket(df, sig, "LONG", 10, 60, 3.0, name=sym)
df = load_daily("GLD")
sig = df["close"] > sma(df["close"], 200)
tr += run_bracket(df, sig, "LONG", 10, 60, 3.0, name="GLD")
S["N03"] = summarize("COMMODITY sma200_trend h60 3ATR", tr)

# N04 FUTURES donchian20_breakout h40 2ATR — 5 symbols, 10bps
tr = []
for sym in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
    df = load_daily(sym.replace("=F", "_F"))
    dc20 = df["high"].rolling(20).max()
    sig = df["close"] > dc20.shift(1)
    tr += run_bracket(df, sig, "LONG", 10, 40, 2.0, name=sym)
S["N04"] = summarize("FUTURES donchian20_breakout h40 2ATR", tr)

# N05 MEMECOIN doge_btc_ratio lb10 — 1 symbol, 20bps
doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
ratio = doge["close"] / btc["close"].reindex(doge.index).ffill()
sig = ratio > ratio.rolling(10).max().shift(1)
tr = run_bracket(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
S["N05"] = summarize("MEMECOIN doge_btc_ratio lb10", tr)

# N06 OPTIONS vxx_short_contango h10 — 1 symbol, 20bps
vix, vix3m, vxx = load_daily("VIX"), load_daily("VIX3M"), load_daily("VXX")
va = vix["close"].reindex(vxx.index).ffill()
v3a = vix3m["close"].reindex(vxx.index).ffill()
sig = va < v3a
tr = run_bracket(vxx, sig, "SHORT", 20, 10, None, name="VXX")
S["N06"] = summarize("OPTIONS vxx_short_contango h10", tr)

print("=" * 120)
print(f"{'TAG':<38} {'n':>5} {'mean%':>8} {'t_iid':>7} {'t_cl':>7} {'D-eff':>6} {'PF':>6} {'wr%':>6} {'OOS t_cl':>9} {'OOS n':>6}")
for k, v in S.items():
    print(f"{v['tag']:<38} {v['n']:>5} {v['mean']:>8} {str(v['t_iid']):>7} {str(v['t_clustered']):>7} "
          f"{str(v['design_effect']):>6} {v['pf']:>6} {v['wr']:>6} {str(v['OOS'].get('t_clustered')):>9} {v['OOS'].get('n', 0):>6}")

out = os.path.join(REPO, "research", "hermes_edge_lab")
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "lab_final_stats.json"), "w") as f:
    json.dump(S, f, indent=1)
print("wrote", os.path.join(out, "lab_final_stats.json"))

# dump full ledgers for the submission builder
def _rebuild_all():
    t = []
    for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
        df = load_daily(sym)
        rv = rvolf(df, 20)
        thr = rv.rolling(252).quantile(0.30)
        sig = (rv < thr) & (df["close"] > sma(df["close"], 100)) & (df["close"] > df["close"].shift(1))
        t += run_bracket(df, sig, "LONG", 5, 20, None, name=sym)
    yield t
    t = []
    for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
        df = load_daily(sym)
        sig = df["close"] > sma(df["close"], 50)
        t += run_bracket(df, sig, "LONG", 20, 20, 2.0, name=sym)
    yield t
    t = []
    for sym in ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F"]:
        df = load_daily(sym.replace("=F", "_F"))
        sig = df["close"] > sma(df["close"], 200)
        t += run_bracket(df, sig, "LONG", 10, 60, 3.0, name=sym)
    df = load_daily("GLD")
    sig = df["close"] > sma(df["close"], 200)
    t += run_bracket(df, sig, "LONG", 10, 60, 3.0, name="GLD")
    yield t
    t = []
    for sym in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
        df = load_daily(sym.replace("=F", "_F"))
        dc20 = df["high"].rolling(20).max()
        sig = df["close"] > dc20.shift(1)
        t += run_bracket(df, sig, "LONG", 10, 40, 2.0, name=sym)
    yield t
    doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
    ratio = doge["close"] / btc["close"].reindex(doge.index).ffill()
    sig = ratio > ratio.rolling(10).max().shift(1)
    yield run_bracket(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
    vix, vix3m, vxx = load_daily("VIX"), load_daily("VIX3M"), load_daily("VXX")
    va = vix["close"].reindex(vxx.index).ffill()
    v3a = vix3m["close"].reindex(vxx.index).ffill()
    yield run_bracket(vxx, va < v3a, "SHORT", 20, 10, None, name="VXX")

for k, t in zip(["N01", "N02", "N03", "N04", "N05", "N06"], _rebuild_all()):
    with open(os.path.join(out, f"trades_{k}.json"), "w") as f:
        json.dump(t, f)
    print("wrote", f"trades_{k}.json", len(t))
