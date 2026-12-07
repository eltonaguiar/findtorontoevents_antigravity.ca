#!/usr/bin/env python3
"""Hermes edge lab — round 2 (variant grids with PRE-DECLARED keep rule).

Keep rule (stated before the run):
  pass iff n>=100, net>0 at stated cost, t>=2, PF>=1.2, OOS mean>0 (2019-01-01 split),
  and t > current class leader t (if leader t < 2, t>=2 suffices).
  One winner per class: highest OOS t among passers, ties by PF.

Leader t (from hub render 2026-12-04):
  CRYPTO 4.48 | EQUITY 3.95 | ETF 5.61 | FOREX 0.30 | COMMODITY 3.34
  BOND 0.81 | FUTURES 1.96 | MEMECOIN 0.71 | OPTIONS -0.42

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
    a = atr(df)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    sig_set = set(sig[sig].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None and t in sig_set:
            e_px = o.iloc[i]
            stop = None
            if atr_mult and not math.isnan(a.iloc[i - 1]):
                stop = e_px - atr_mult * a.iloc[i - 1] if side == "LONG" else e_px + atr_mult * a.iloc[i - 1]
            pos = dict(entry_i=i, entry_ts=df.index[i], entry_px=float(e_px), stop=stop, side=side)
            continue
        if pos is None:
            continue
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
        elif i >= pos["entry_i"] + hold:
            exit_i, reason, px = i, "TIME", c.iloc[i]
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["entry_px"] - 1) * 100
            trades.append(dict(symbol=name, side=pos["side"],
                               entry_ts=str(pos["entry_ts"].date()), entry_px=round(pos["entry_px"], 6),
                               exit_ts=str(df.index[exit_i].date()), exit_px=round(float(px), 6),
                               exit_reason=reason, cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4)))
            pos = None
    return trades

def run_trend(df, sig_long, sig_short, cost_bps, atr_mult, name="X"):
    """Trend follower: hold until opposite signal (or stop if atr_mult)."""
    a = atr(df)
    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    trades, pos = [], None
    ls, ss = set(sig_long[sig_long].index), set(sig_short[sig_short].index)
    for i in range(1, len(df)):
        t = df.index[i - 1]
        if pos is None:
            if t in ls:
                e = o.iloc[i]; stop = e - atr_mult * a.iloc[i-1] if (atr_mult and not math.isnan(a.iloc[i-1])) else None
                pos = dict(ei=i, ets=df.index[i], epx=float(e), stop=stop, side="LONG")
            elif t in ss:
                e = o.iloc[i]; stop = e + atr_mult * a.iloc[i-1] if (atr_mult and not math.isnan(a.iloc[i-1])) else None
                pos = dict(ei=i, ets=df.index[i], epx=float(e), stop=stop, side="SHORT")
            continue
        exit_i = reason = px = None
        if pos["side"] == "LONG":
            if pos["stop"] is not None and l.iloc[i] <= pos["stop"]:
                # Gap-aware fill: an open below the stop fills at the open.
                exit_i, reason, px = i, "STOP", min(float(o.iloc[i]), pos["stop"])
            elif t in ss:
                exit_i, reason, px = i, "SIGNAL", o.iloc[i]
        else:
            if pos["stop"] is not None and h.iloc[i] >= pos["stop"]:
                # Gap-aware fill: an open above the stop fills at the open.
                exit_i, reason, px = i, "STOP", max(float(o.iloc[i]), pos["stop"])
            elif t in ls:
                exit_i, reason, px = i, "SIGNAL", o.iloc[i]
        if exit_i is not None:
            mult = 1 if pos["side"] == "LONG" else -1
            gross = mult * (px / pos["epx"] - 1) * 100
            trades.append(dict(symbol=name, side=pos["side"],
                               entry_ts=str(pos["ets"].date()), entry_px=round(pos["epx"], 6),
                               exit_ts=str(df.index[exit_i].date()), exit_px=round(float(px), 6),
                               exit_reason=reason, cost_bps_rt=cost_bps,
                               gross_pct=round(gross, 4), net_pct=round(gross - cost_bps / 100, 4)))
            pos = None
    return trades

def stats(trades):
    if not trades:
        return {"n": 0}
    nets = np.array([t["net_pct"] for t in trades])
    wins, losses = nets[nets > 0], nets[nets <= 0]
    n = len(nets); mean = float(nets.mean())
    sd = float(nets.std(ddof=1)) if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd > 0 else 0.0
    pf = float(wins.sum() / abs(losses.sum())) if losses.sum() != 0 else float("inf")
    is_tr = [x for x in trades if x["entry_ts"] < OOS_CUT]
    oos_tr = [x for x in trades if x["entry_ts"] >= OOS_CUT]
    def sub(x):
        if not x:
            return {"n": 0}
        m = float(np.mean([y["net_pct"] for y in x]))
        s = float(np.std([y["net_pct"] for y in x], ddof=1)) if len(x) > 1 else 0.0
        return {"n": len(x), "mean": round(m, 3), "t": round(m / (s / math.sqrt(len(x))), 2) if s > 0 else None}
    return dict(n=n, mean=round(mean, 3), t=round(t, 2), pf=round(pf, 2),
                wr=round(100 * len(wins) / n, 1),
                window=f"{trades[0]['entry_ts']} to {trades[-1]['exit_ts']}",
                IS=sub(is_tr), OOS=sub(oos_tr))

def cost2(trades):
    """Re-stat with cost doubled (robustness)."""
    x = [dict(t, net_pct=round(t["net_pct"] - t["cost_bps_rt"] / 100, 4)) for t in trades]
    return stats(x)

RESULTS = []

def record(cls, tag, trades, leader_note=""):
    s = stats(trades)
    c2 = cost2(trades) if trades else {}
    s["cost2"] = {k: c2.get(k) for k in ("n", "mean", "t", "pf")}
    RESULTS.append(dict(cls=cls, tag=tag, **s, leader_t=LEADER_T.get(cls), leader_note=leader_note))
    return s

# =============== VOL-SQUEEZE FAMILY (equity winner + other classes) ===============
print("vol-squeeze family ...")
def vol_squeeze(df, cost, name, rv_n=20, pct=0.30, look=252, hold=20, use_sma=100):
    rv = rvolf(df, rv_n)
    thr = rv.rolling(look).quantile(pct)
    sig = (rv < thr) & (df["close"] > sma(df["close"], use_sma)) & (df["close"] > df["close"].shift(1))
    return run_bracket(df, sig, "LONG", cost, hold, None, name=name)

tr = []
for sym in ["NVDA", "MSFT", "AAPL", "SPY", "QQQ"]:
    tr += vol_squeeze(load_daily(sym), 5, sym)
record("EQUITY", "vol_squeeze_trend (confirmed r1)", tr)

tr = []
for sym in ["CL_F", "GC_F", "HG_F", "NG_F", "SI_F", "GLD"]:
    tr += vol_squeeze(load_daily(sym), 10, sym.replace("_F", "=F"))
record("COMMODITY", "vol_squeeze_trend xcomm", tr)

tr = []
for sym in ["CL=F", "GC=F", "HG=F", "NG=F", "SI=F"]:
    tr += vol_squeeze(load_daily(sym.replace("=F", "_F")), 10, sym)
record("FUTURES", "vol_squeeze_trend xcomm", tr)

tr = []
for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
    tr += vol_squeeze(load_daily(sym), 20, sym)
record("CRYPTO", "vol_squeeze_trend crypto", tr)

# =============== FOREX: SMA trend follower, both sides ===============
print("forex trend ...")
for look in [100, 200]:
    tr = []
    for sym in ["EURUSD=X", "GBPUSD=X", "AUDUSD=X", "NZDUSD=X", "USDCAD=X", "USDJPY=X", "USDCHF=X"]:
        df = load_daily(sym)
        s = sma(df["close"], look)
        tr += run_trend(df, df["close"] > s, df["close"] < s, 10, None, name=sym)
    record("FOREX", f"sma{look}_trend_follow both-side", tr)

# =============== BOND: yield-trend grid + vol-squeeze ===============
print("bond ...")
tlf, shyf = load_daily("TLT"), load_daily("SHY")
y10 = load_fred("DGS10").reindex(tlf.index).ffill()
for nbps, thr in [(5, 15), (10, 8), (10, 15), (20, 25)]:
    dy = (y10 - y10.shift(nbps)) * 100
    tr = run_bracket(tlf, dy < -thr, "LONG", 5, 20, None, name="TLT")
    tr += run_bracket(shyf, dy > thr, "LONG", 5, 20, None, name="SHY")
    record("BOND", f"yield_trend dy{nbps}<{thr}bps", tr)
record("BOND", "vol_squeeze_trend TLT", vol_squeeze(tlf, 5, "TLT"))

# =============== COMMODITY/FUTURES: 12-1 rank on 26y data, hold grid ===============
print("xcomm rank ...")
comms = {s: load_daily(s) for s in ["CL_F", "GC_F", "HG_F", "NG_F", "SI_F"]}
comms["GLD"] = load_daily("GLD")
comms["PL"] = (load_daily("PL_F") if os.path.exists(os.path.join(HUB, "PL_F_1d.csv")) else
    pd.read_csv(os.path.join(REPO, "data", "cache", "longpanel", "PL_F_1d.csv"), parse_dates=["Date"]).set_index("Date").rename(columns=str.lower))
for hold in [21, 42, 63]:
    for stop in [2.0, None]:
        tr = []
        # union calendar: rank at each 21d step over symbols with >=64 bars history
        all_dates = sorted(set().union(*[set(d.index) for d in comms.values()]))
        atr_c = {s: atr(d) for s, d in comms.items()}
        step_dates = all_dates[::21]
        for k, t in enumerate(step_dates[:-1]):
            nxt = step_dates[k + 1]
            mom = {}
            for s, d in comms.items():
                sub = d.loc[:t]
                if len(sub) < 64:
                    continue
                r = sub["close"].iloc[-21] / sub["close"].iloc[-63] - 1
                if not math.isnan(r):
                    mom[s] = r
            if len(mom) < 2:
                continue
            ranked = sorted(mom.items(), key=lambda kv: -kv[1])[:2]
            for s, m in ranked:
                d = comms[s]
                if nxt not in d.index or t not in d.index:
                    continue
                i0 = d.index.get_loc(t)
                if i0 + 1 >= len(d):
                    continue
                e_px = d["open"].iloc[i0 + 1]
                st = None
                if stop:
                    av = atr_c[s].iloc[i0]
                    st = e_px - stop * av if not math.isnan(av) else None
                end_i = min(i0 + hold, len(d) - 1)
                exit_i = reason = px = None
                for i in range(i0 + 1, end_i + 1):
                    if st is not None and d["low"].iloc[i] <= st:
                        exit_i, reason, px = i, "STOP", st
                        break
                if exit_i is None:
                    exit_i, reason, px = end_i, "TIME", d["close"].iloc[end_i]
                gross = (px / e_px - 1) * 100
                tr.append(dict(symbol=s.replace("_F", "=F") if s.endswith("_F") else s, side="LONG",
                               entry_ts=str(d.index[i0 + 1].date()), entry_px=round(float(e_px), 4),
                               exit_ts=str(d.index[exit_i].date()), exit_px=round(float(px), 4),
                               exit_reason=reason, cost_bps_rt=10,
                               gross_pct=round(gross, 4), net_pct=round(gross - 1.0, 4)))
        record("COMMODITY", f"rank12_1 hold{hold} stop{stop}", tr)
        record("FUTURES", f"rank12_1 hold{hold} stop{stop}", tr)

# =============== CRYPTO: dd-reclaim grid ===============
print("crypto dd-reclaim ...")
for dd in [0.10, 0.15, 0.20]:
    for hold in [10, 20]:
        for stop in [2.0, None]:
            tr = []
            for sym in ["BTC-USD", "ETH-USD", "SOL-USD"]:
                df = load_daily(sym)
                hh = df["high"].rolling(20).max()
                sig = (df["close"] <= (1 - dd) * hh.shift(1)) & (df["close"] > df["high"].shift(1))
                tr += run_bracket(df, sig, "LONG", 20, hold, stop, name=sym)
            record("CRYPTO", f"dd_reclaim dd{int(dd*100)} h{hold} stop{stop}", tr)

# =============== MEMECOIN: DOGE/BTC ratio grid ===============
print("memecoin ...")
doge = load_daily("DOGE-USD"); btc = load_daily("BTC-USD")
ratio = doge["close"] / btc["close"].reindex(doge.index).ffill()
btc_sma100 = sma(btc["close"].reindex(doge.index).ffill(), 100)
for lb in [10, 20, 30]:
    for regime in [True, False]:
        sig = ratio > ratio.rolling(lb).max().shift(1)
        if regime:
            sig = sig & (btc["close"].reindex(doge.index).ffill() > btc_sma100)
        tr = run_bracket(doge, sig, "LONG", 20, 10, 2.0, name="DOGE-USD")
        record("MEMECOIN", f"doge_btc_ratio lb{lb} regime{regime}", tr)

# =============== ETF: 12-6 top-3 replica + inverse-vol ===============
print("etf ...")
etfs = {s: load_daily(s) for s in ["SPY", "QQQ", "IWM", "GLD", "TLT", "HYG"]}
for stop in [2.0, None]:
    tr = []
    for ri in range(63, len(next(iter(etfs.values())).index), 21):
        t = next(iter(etfs.values())).index[ri]
        mom = {}
        for s, d in etfs.items():
            sub = d.loc[:t]
            if len(sub) >= 64:
                r = sub["close"].iloc[-21] / sub["close"].iloc[-63] - 1
                if not math.isnan(r):
                    mom[s] = r
        if len(mom) < 3:
            continue
        ranked = sorted(mom.items(), key=lambda kv: -kv[1])[:3]
        if all(m < 0 for _, m in ranked):
            continue
        for s, m in ranked:
            d = etfs[s]
            if t not in d.index:
                continue
            i0 = d.index.get_loc(t)
            if i0 + 1 >= len(d):
                continue
            e_px = d["open"].iloc[i0 + 1]
            st = None
            if stop:
                av = atr(d).iloc[i0]
                st = e_px - stop * av if not math.isnan(av) else None
            end_i = min(i0 + 63, len(d) - 1)
            exit_i = reason = px = None
            for i in range(i0 + 1, end_i + 1):
                if st is not None and d["low"].iloc[i] <= st:
                    exit_i, reason, px = i, "STOP", st
                    break
            if exit_i is None:
                exit_i, reason, px = end_i, "TIME", d["close"].iloc[end_i]
            gross = (px / e_px - 1) * 100
            tr.append(dict(symbol=s, side="LONG",
                           entry_ts=str(d.index[i0 + 1].date()), entry_px=round(float(e_px), 4),
                           exit_ts=str(d.index[exit_i].date()), exit_px=round(float(px), 4),
                           exit_reason=reason, cost_bps_rt=5,
                           gross_pct=round(gross, 4), net_pct=round(gross - 0.5, 4)))
    record("ETF", f"mom12_6 top3 h63 stop{stop}", tr)

# =============== print ===============
print("\n" + "=" * 130)
print(f"{'CLS':<10} {'TAG':<38} {'n':>5} {'mean%':>8} {'t':>6} {'PF':>6} {'wr%':>6} {'OOS t':>7} {'OOS n':>6} {'OOS mean':>9} {'@2x t':>7} {'leaderT':>8}")
for r in RESULTS:
    if r["n"] == 0:
        continue
    oos = r.get("OOS", {})
    c2 = r.get("cost2", {})
    print(f"{r['cls']:<10} {r['tag']:<38} {r['n']:>5} {r['mean']:>8} {r['t']:>6} {r['pf']:>6} {r['wr']:>6} "
          f"{str(oos.get('t')):>7} {oos.get('n', 0):>6} {str(oos.get('mean')):>9} {str(c2.get('t')):>7} {r.get('leader_t',''):>8}")

# keep-rule application
print("\n=== KEEP-RULE PASSERS (n>=100, net>0, t>=2, PF>=1.2, OOS mean>0, t>leaderT) ===")
best = {}
for r in RESULTS:
    if r["n"] < 100 or r.get("mean", 0) <= 0 or r.get("t", 0) < 2 or r.get("pf", 0) < 1.2:
        continue
    oos = r.get("OOS", {})
    if (oos.get("mean") or 0) <= 0:
        continue
    lt = r.get("leader_t") or 0
    if lt >= 2 and r["t"] <= lt:
        continue
    ok = True
    print(f"PASS {r['cls']:<10} {r['tag']:<38} n={r['n']} t={r['t']} PF={r['pf']} OOS t={oos.get('t')} (leader {lt})")
    key = (oos.get("t") or 0, r.get("pf", 0))
    if r["cls"] not in best or key > best[r["cls"]][0]:
        best[r["cls"]] = (key, r["tag"], r)
print("\n=== BEST PER CLASS (highest OOS t) ===")
for c, (k, tag, r) in best.items():
    print(f"{c:<10} {tag:<38} n={r['n']} t={r['t']} PF={r['pf']} OOS t={k[0]}")

with open(os.path.join(os.path.dirname(__file__), "lab_hermes_edge_r2.json"), "w") as f:
    json.dump(RESULTS, f, indent=1, default=str)
print("\nwrote lab_hermes_edge_r2.json")
