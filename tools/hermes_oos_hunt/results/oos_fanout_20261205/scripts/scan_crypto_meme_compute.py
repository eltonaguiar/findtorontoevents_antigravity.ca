#!/usr/bin/env python3
"""Leaf scan: CRYPTO+MEMECOIN live picks (paper-only). Engine's own signal code."""
import os, sys, json, math
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_DIR = r"C:/Users/zerou/fte_repo/tools/hermes_oos_hunt"
sys.path.insert(0, ENGINE_DIR)

import engine
from engine import summarize, Trade, get_series, sma, rsi
import candidates as C

OUT_DIR = HERE
OOS_START = pd.Timestamp("2019-01-01")

def gate_battery(rule, cls, trades):
    """Replicate accept_candidate battery on engine trades."""
    cost_floor = {"CRYPTO":40, "MEMECOIN":40}[cls]
    net_edge_min = 1.5 * cost_floor / 100.0  # percent
    s = summarize(trades)
    if s is None:
        return None, None, "no trades"
    nets = np.array([t.net_pct for t in trades])
    gross = np.array([t.gross_pct for t in trades])
    n = len(nets)
    mean = float(nets.mean())
    k = max(1, round(n*0.05))
    trimmed = np.sort(nets)[:n-k]
    t_mean = float(trimmed.mean())
    m3 = float(((nets-mean)**3).mean()); m2 = float(((nets-mean)**2).mean())
    skew = m3/(m2**1.5) if m2 > 0 else 0.0
    wr = float((gross > 0).mean()*100)
    is_t = [t for t in trades if t.entry_dt < OOS_START]
    oos_t = [t for t in trades if t.entry_dt >= OOS_START]
    g = {}
    g["net_edge"] = mean >= net_edge_min
    g["tail_top5_drop"] = t_mean > 0
    g["is_coverage"] = len(is_t) >= 30
    g["wr_or_skew"] = (wr >= 35 or abs(skew) < 2)
    g["oos_n"] = len(oos_t) >= 30
    g["all_pass"] = all(g.values())
    stats = {
        "n": n, "mean_net_pct": round(mean,4), "t": round(s["t"],3),
        "pf": round(s["pf"],3), "wr": round(wr,1), "skew": round(skew,2),
        "is_n": len(is_t), "oos_n": len(oos_t),
        "oos_mean": round(s["oos"]["mean"],4) if s["oos"] else None,
        "oos_t": round(s["oos"]["t"],3) if s["oos"] else None,
        "tail_mean_after_drop_top5": round(t_mean,4),
        "net_edge_min_pct": round(net_edge_min,4),
    }
    return g, stats, None

def last_full_row(df):
    """Drop NaN rows (union calendar partials) and return last FULL row."""
    d = df.dropna()
    return d.iloc[-1], d

# ---------------- R5: daily RSI mean-reversion ----------------
def r5_live(univ=("BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT")):
    out = {}
    for sym in univ:
        df = get_series("CRYPTO", sym)
        if df is None:
            out[sym] = {"err":"no cache"}; continue
        c = df["Close"]
        r = rsi(c)
        s200 = sma(c, 200)
        d = c.diff()
        red3 = (d < 0).rolling(3).sum() >= 3
        sig = (r < 28) & (c < s200) & red3
        comb = pd.DataFrame({"r":r,"s200":s200,"red3":red3,"sig":sig}).dropna()
        last = comb.iloc[-1]
        out[sym] = {
            "last_bar": str(df.index[-1].date()),
            "last_full_bar": str(comb.index[-1].date()),
            "rsi14": round(float(last["r"]),2),
            "below_sma200": bool(last["s200"] > c.loc[comb.index[-1]]),
            "red3": bool(last["red3"]),
            "fires": bool(last["sig"]),
            "close_ref": float(c.loc[comb.index[-1]]),
        }
    return out

# ---------------- R6: weekly Friday risk-parity momentum (base rule) ----------------
def r6_live(univ=("BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"), look=90):
    data = {s: get_series("CRYPTO", s) for s in univ}
    base = data["BTCUSDT"]
    fridays = [d for d in base.index if d.dayofweek == 4]
    f = fridays[-1]  # last Friday = 2026-12-04
    scores = {}
    for s, df in data.items():
        sub = df.loc[:f]
        if len(sub) < look + 30:
            scores[s] = {"err":"insufficient history"}; continue
        c = sub["Close"]
        mom = c.iloc[-1]/c.iloc[-1-look] - 1
        vol = c.iloc[-31:-1].std()
        if mom > 0 and vol > 0:
            scores[s] = {"score": float(mom/vol), "mom": float(mom), "vol": float(vol),
                         "close_ref": float(c.iloc[-1]), "fires": True}
        else:
            scores[s] = {"score": float(mom/vol) if vol>0 else None, "mom": float(mom),
                         "vol": float(vol) if not math.isnan(vol) else None,
                         "close_ref": float(c.iloc[-1]), "fires": False}
    after = base.index[base.index > f]
    mon_in = after[0] if len(after) else None
    return {"signal_friday": str(f.date()), "mon_in": str(mon_in.date()) if mon_in is not None else None,
            "symbols": scores}

# ---------------- R18: monthly risk-parity momentum ----------------
def r18_live(univ=("BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"), look=90):
    data = {s: get_series("CRYPTO", s) for s in univ}
    base = data["BTCUSDT"]
    months = sorted(set((d.year, d.month) for d in base.index))
    # last completed month-end
    (y,m) = months[-1]
    sub = base.index[(base.index.year==y)&(base.index.month==m)]
    f = sub[-1]
    after = base.index[base.index > f]
    mon_in = after[0] if len(after) else None
    scores = {}
    for s, df in data.items():
        sdf = df.loc[:f]
        if len(sdf) < look + 30:
            scores[s] = {"err":"insufficient history"}; continue
        c = sdf["Close"]
        mom = c.iloc[-1]/c.iloc[-1-look] - 1
        vol = c.iloc[-31:-1].std()
        if mom > 0 and vol > 0:
            scores[s] = {"score": float(mom/vol), "mom": float(mom), "vol": float(vol),
                         "close_ref": float(c.iloc[-1]), "fires": True}
        else:
            scores[s] = {"score": float(mom/vol) if vol>0 else None, "mom": float(mom),
                         "vol": float(vol) if not math.isnan(vol) else None,
                         "close_ref": float(c.iloc[-1]), "fires": False}
    return {"signal_month_end": str(f.date()), "next_open": str(mon_in.date()) if mon_in is not None else None,
            "symbols": scores}

# ---------------- R13: memecoin RSI mean-reversion ----------------
def r13_live(univ=("DOGEUSDT","SHIBUSDT","PEPEUSDT")):
    out = {}
    for sym in univ:
        df = get_series("MEMECOIN", sym)
        if df is None:
            out[sym] = {"err":"no cache"}; continue
        c = df["Close"]
        r = rsi(c)
        s50 = sma(c, 50)
        sig = (r < 25) & (c < s50)
        comb = pd.DataFrame({"r":r,"s50":s50,"sig":sig}).dropna()
        last = comb.iloc[-1]
        out[sym] = {
            "last_bar": str(df.index[-1].date()),
            "last_full_bar": str(comb.index[-1].date()),
            "rsi14": round(float(last["r"]),2),
            "below_sma50": bool(last["s50"] > c.loc[comb.index[-1]]),
            "fires": bool(last["sig"]),
            "close_ref": float(c.loc[comb.index[-1]]),
        }
    return out

def main():
    res = {}
    # Backtest stats + gates
    for rule, fn, cls in [
        ("R5_crypto_rsi_rev", C.r5_crypto_rsi_rev, "CRYPTO"),
        ("R6_crypto_rp_mom", C.r6_crypto_rp_mom, "CRYPTO"),
        ("R18_crypto_monthly_rp_mom", C.r18_crypto_monthly_rp_mom, "CRYPTO"),
        ("R13_meme_rev", C.r13_meme_rev, "MEMECOIN"),
    ]:
        trades = fn()
        g, stats, err = gate_battery(rule, cls, trades)
        res[rule] = {"class": cls, "n_trades": len(trades), "gates": g, "stats": stats, "err": err}
    # Live signals
    res["_live_r5"] = r5_live()
    res["_live_r6"] = r6_live()
    res["_live_r18"] = r18_live()
    res["_live_r13"] = r13_live()
    # forward book open pairs
    fb = json.load(open(os.path.join(ENGINE_DIR, "forward_book.json"), encoding="utf-8"))
    open_pairs = [(p["strategy"], p["symbol"]) for p in fb.get("picks", []) if p.get("status") == "OPEN"]
    res["_forward_open_pairs"] = open_pairs
    print(json.dumps(res, indent=1, default=str))

if __name__ == "__main__":
    main()
