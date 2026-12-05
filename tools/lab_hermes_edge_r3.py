#!/usr/bin/env python3
"""Hermes edge lab — round 3. Focused candidates for the weak-leader classes
(FOREX, BOND, OPTIONS, FUTURES) plus re-checks on CRYPTO/COMMODITY/ETF.

Keep rule (same as r2): n>=100, net>0 at stated cost, t>=2, PF>=1.2, OOS mean>0,
and t > class leader t. One winner per class: highest OOS t, ties by PF.
PAPER ONLY.
"""
from __future__ import annotations
import json, math, os
import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(REPO, "data", "cache", "hub_scan")
FRED = os.path.join(REPO, "data", "cache", "fred")
OOS_CUT = "2019-01-01"
LEADER_T = {"CRYPTO": 4.48, "EQUITY": 3.95, "ETF": 5.61, "FOREX": 0.30, "COMMODITY": 3.34,
            "BOND": 0.81, "FUTURES": 1.96, "MEMECOIN": 0.71, "OPTIONS": -0.42}

def load_daily(sym):
    df = pd.read_csv(os.path.join(HUB, f"{sym}_1d.csv"), parse_dates=["Date"]).set_index("Date").sort_index()
    return df[["open", "high", "low", "close", "volume"]].astype(float)

def load_fred(series):
    df = pd.read_csv(os.path.join(FRED, f"{series}.csv"))
    return pd.Series(df[series].astype(float).values,
                     index=pd.to_datetime(df["observation_date"])).sort_index()

def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    pc = c.shift(1)
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()

def sma(s, n):
    return s.rolling(n).mean()

def rvolf(df, n=20):
    return df["close"].pct_change().rolling(n).std() * math.sqrt(252)

def run_bracket(df, sig, side, cost_bps, hold, atr_mult=None, name="X"):
    a = atr(df); o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e = o.iloc[i]
            stop = None
            if atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e - atr_mult * a.iloc[i - 1] if side == "LONG" else e + atr_mult * a.iloc[i - 1]
            pos = dict(ei=i, ets=df.index[i], epx=float(e), stop=stop, side=side); continue
        if pos is None: continue
        if pos["side"] == "LONG":
            hit = pos["stop"] is not None and l.iloc[i] <= pos["stop"]
        else:
            hit = pos["stop"] is not None and h.iloc[i] >= pos["stop"]
        exit_i = reason = px = None
        if hit: exit_i, reason, px = i, "STOP", pos["stop"]
        elif i >= pos["ei"] + hold: exit_i, reason, px = i, "TIME", c.iloc[i]
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            trades.append(dict(symbol=name, side=pos["side"], entry_ts=str(pos["ets"].date()),
                               entry_px=round(pos["epx"], 6), exit_ts=str(df.index[exit_i].date()),
                               exit_px=round(float(px), 6), exit_reason=reason, cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4)))
            pos = None
    return trades

def stats(trades):
    if not trades: return {"n": 0}
    nets = np.array([t["net_pct"] for t in trades])
    wins, losses = nets[nets > 0], nets[nets <= 0]
    n = len(nets); mean = float(nets.mean())
    sd = float(nets.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd > 0 else 0.0
    pf = float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")
    def sub(x):
        if not x: return {"n": 0}
        m = float(np.mean([y["net_pct"] for y in x])); s = float(np.std([y["net_pct"] for y in x], ddof=1)) if len(x) > 1 else 0.0
        return {"n": len(x), "mean": round(m, 3), "t": round(m / (s / math.sqrt(len(x))), 2) if s > 0 else None}
    is_tr = [x for x in trades if x["entry_ts"] < OOS_CUT]
    oos_tr = [x for x in trades if x["entry_ts"] >= OOS_CUT]
    return dict(n=n, mean=round(mean, 3), t=round(t, 2), pf=round(pf, 2),
                wr=round(100 * len(wins) / n, 1),
                window=f"{trades[0]['entry_ts']} to {trades[-1]['exit_ts']}",
                IS=sub(is_tr), OOS=sub(oos_tr))

def cost2(trades):
    x = [dict(t, net_pct=round(t["net_pct"] - t["cost_bps_rt"] / 100, 4)) for t in trades]
    return stats(x)

RESULTS = []
def record(cls, tag, trades):
    s = stats(trades); c2 = cost2(trades) if trades else {}
    s["cost2"] = {k: c2.get(k) for k in ("n", "mean", "t", "pf")}
    RESULTS.append(dict(cls=cls, tag=tag, **s, leader_t=LEADER_T.get(cls)))
    return s

# ---------------- FOREX ----------------
fx_syms = ["EURUSD=X", "GBPUSD=X", "AUDUSD=X", "NZDUSD=X", "USDCAD=X", "USDJPY=X", "USDCHF=X"]
fdfs = {s: load_daily(s) for s in fx_syms}
# (a) cross-pair 20d momentum: long the pair with the best 20d return, short the worst, hold 20d
# Build a daily return panel
close_panel = pd.DataFrame({s: d["close"] for s, d in fdfs.items()})
ret20 = close_panel.pct_change(20)
idx = close_panel.dropna().index
# collect momentum trades
mom_trades = []
for i in range(len(idx) - 20):
    t = idx[i]
    row = ret20.loc[t].dropna()
    if len(row) < 4: continue
    best, worst = row.idxmax(), row.idxmin()
    for s, side, r in [(best, "LONG", row[best]), (worst, "SHORT", row[worst])]:
        if abs(r) < 0.01: continue
        d = fdfs[s]
        if t not in d.index: continue
        i0 = d.index.get_loc(t)
        if i0 + 1 >= len(d): continue
        e = d["open"].iloc[i0 + 1]
        ei = min(i0 + 1 + 20, len(d) - 1)
        mult = 1 if side == "LONG" else -1
        gross = mult * (d["close"].iloc[ei] / e - 1) * 100
        mom_trades.append(dict(symbol=s, side=side, entry_ts=str(d.index[i0 + 1].date()),
                               entry_px=round(float(e), 6), exit_ts=str(d.index[ei].date()),
                               exit_px=round(float(d["close"].iloc[ei]), 6), exit_reason="TIME",
                               cost_bps_rt=10, gross_pct=round(gross, 4), net_pct=round(gross - 1.0, 4)))
# dedupe by (symbol, entry_ts)
seen = set(); dedup = []
for x in sorted(mom_trades, key=lambda z: (z["entry_ts"], z["symbol"])):
    k = (x["symbol"], x["entry_ts"])
    if k in seen: continue
    seen.add(k); dedup.append(x)
record("FOREX", "xpair_20d_momentum top/bot", dedup)

# (b) trend with trending-regime filter (20d ATR% above its 6m 50th pct)
for look in [100]:
    tr = []
    for s in fx_syms:
        d = fdfs[s]
        sm = sma(d["close"], look)
        a = atr(d)
        atrpct = (a / d["close"]).rolling(126).rank(pct=True)
        trending = atrpct > 0.5
        long_sig = (d["close"] > sm) & trending
        short_sig = (d["close"] < sm) & trending
        tr += run_bracket(d, long_sig, "LONG", 10, 40, 2.0, name=s)
        tr += run_bracket(d, short_sig, "SHORT", 10, 40, 2.0, name=s)
    record("FOREX", f"sma{look}_trend vol-regime-gated", tr)

# ---------------- BOND ----------------
tlf, ief, shy = load_daily("TLT"), load_daily("IEF"), load_daily("SHY")
y2, y10, y10y2 = load_fred("DGS2"), load_fred("DGS10"), load_fred("T10Y2Y")
# (a) TLT trend + falling 10y
y10a = y10.reindex(tlf.index).ffill()
t_ma200 = sma(tlf["close"], 200)
y_falling = y10a < y10a.shift(20)
sig = (tlf["close"] > t_ma200) & y_falling
record("BOND", "TLT_trend200 + 10y_falling", run_bracket(tlf, sig, "LONG", 5, 30, None, name="TLT"))
# (b) duration rotation: long TLT when 2s10s rising, else SHY
c2y = y10y2.reindex(tlf.index).ffill()
steep = c2y > c2y.shift(20)
tr = run_bracket(tlf, steep, "LONG", 5, 30, None, name="TLT")
tr += run_bracket(shy, ~steep & (shy["close"].reindex(shy.index) > 0), "LONG", 5, 30, None, name="SHY")
record("BOND", "duration_rotation 2s10s", tr)
# (c) TLT momentum 63d + 200d MA
t_mom = tlf["close"].pct_change(63)
sig = (t_mom > 0) & (tlf["close"] > t_ma200)
record("BOND", "TLT_mom63 + 200d", run_bracket(tlf, sig, "LONG", 5, 42, None, name="TLT"))

# ---------------- OPTIONS ----------------
vix, vix3m, vxx = load_daily("VIX"), load_daily("VIX3M"), load_daily("VXX")
vix_a = vix["close"].reindex(vxx.index).ffill()
vix3m_a = vix3m["close"].reindex(vxx.index).ffill()
contango = vix_a < vix3m_a
# (a) short VXX in contango (harvest decay), 10d hold
tr = run_bracket(vxx, contango, "SHORT", 20, 10, None, name="VXX")
record("OPTIONS", "VXX_short_contango 10d", tr)
# (b) long VXX on backwardation + spike
spike = (vix_a / vix_a.shift(1) - 1) > 0.15
sig = (vix_a > vix3m_a) & spike
tr = run_bracket(vxx, sig, "LONG", 20, 5, None, name="VXX")
record("OPTIONS", "VXX_long_backwardation_spike 5d", tr)
# (c) long VXX on backwardation (any), 10d
tr = run_bracket(vxx, vix_a > vix3m_a, "LONG", 20, 10, None, name="VXX")
record("OPTIONS", "VXX_long_backwardation 10d", tr)

# ---------------- FUTURES ----------------
fu_syms = ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]
fdfs2 = {s: load_daily(s.replace("=F", "_F")) for s in fu_syms}
# (a) SMA200 trend long-only
for look in [100, 200]:
    tr = []
    for s in fu_syms:
        d = fdfs2[s]
        sig = d["close"] > sma(d["close"], look)
        tr += run_bracket(d, sig, "LONG", 10, 60, 3.0, name=s)
    record("FUTURES", f"sma{look}_trend long-only h60 3ATR", tr)
# (b) Donchian 20 breakout
tr = []
for s in fu_syms:
    d = fdfs2[s]
    dc20 = d["high"].rolling(20).max()
    sig = d["close"] > dc20.shift(1)
    tr += run_bracket(d, sig, "LONG", 10, 40, 2.0, name=s)
record("FUTURES", "donchian20_breakout h40 2ATR", tr)

# ---------------- CRYPTO recheck: funding-free trend + squeeze ----------------
cry_syms = ["BTC-USD", "ETH-USD", "SOL-USD"]
cdfs = {s: load_daily(s) for s in cry_syms}
# (a) SMA100 trend long-only 20d hold 2ATR
for look in [50, 100]:
    tr = []
    for s in cry_syms:
        d = cdfs[s]
        sig = d["close"] > sma(d["close"], look)
        tr += run_bracket(d, sig, "LONG", 20, 20, 2.0, name=s)
    record("CRYPTO", f"sma{look}_trend h20 2ATR", tr)

# ---------------- COMMODITY recheck: trend long-only ----------------
com_syms = ["GC=F", "SI=F", "CL=F", "HG=F", "NG=F", "GLD"]
comdfs = {s: (load_daily(s) if s == "GLD" else load_daily(s.replace("=F", "_F"))) for s in com_syms}
for look in [100, 200]:
    tr = []
    for s in com_syms:
        d = comdfs[s]
        sig = d["close"] > sma(d["close"], look)
        tr += run_bracket(d, sig, "LONG", 10, 60, 3.0, name=s)
    record("COMMODITY", f"sma{look}_trend long-only h60 3ATR", tr)

# ================= print =================
print("=" * 130)
print(f"{'CLS':<10} {'TAG':<40} {'n':>5} {'mean%':>8} {'t':>6} {'PF':>6} {'wr%':>6} {'OOS t':>7} {'OOS n':>6} {'OOS mean':>9} {'@2x t':>7} {'leaderT':>8}")
for r in RESULTS:
    if r.get("n", 0) == 0: continue
    oos = r.get("OOS", {}); c2 = r.get("cost2", {})
    print(f"{r['cls']:<10} {r['tag']:<40} {r['n']:>5} {r['mean']:>8} {r['t']:>6} {r['pf']:>6} {r['wr']:>6} "
          f"{str(oos.get('t')):>7} {oos.get('n', 0):>6} {str(oos.get('mean')):>9} {str(c2.get('t')):>7} {r.get('leader_t',''):>8}")

print("\n=== KEEP-RULE PASSERS (n>=100, net>0, t>=2, PF>=1.2, OOS mean>0, t>leaderT) ===")
best = {}
for r in RESULTS:
    if r.get("n", 0) < 100 or r.get("mean", 0) <= 0 or r.get("t", 0) < 2 or r.get("pf", 0) < 1.2: continue
    oos = r.get("OOS", {})
    if (oos.get("mean") or 0) <= 0: continue
    lt = r.get("leader_t") or 0
    if lt >= 2 and r["t"] <= lt: continue
    print(f"PASS {r['cls']:<10} {r['tag']:<40} n={r['n']} t={r['t']} PF={r['pf']} OOS t={oos.get('t')} (leader {lt})")
    key = (oos.get("t") or 0, r.get("pf", 0))
    if r["cls"] not in best or key > best[r["cls"]][0]:
        best[r["cls"]] = (key, r["tag"])
print("\n=== BEST PER CLASS (r3) ===")
for c, (k, tag) in best.items():
    print(f"{c:<10} {tag:<40} OOS t={k[0]}")

with open(os.path.join(os.path.dirname(__file__), "lab_hermes_edge_r3.json"), "w") as f:
    json.dump(RESULTS, f, indent=1, default=str)
print("\nwrote lab_hermes_edge_r3.json")
