#!/usr/bin/env python3
"""Daily-bar fix attempts (R3-MIMO, CRYPTO_BB_BREAKOUT, MEMECOIN_RSI_REVERSAL)."""
import os, sys
sys.path.insert(0, "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205")
import pandas as pd
import numpy as np
import fix_common as C

def run(rid, trades, tag):
    if not trades:
        print("=" * 70)
        print(rid, tag, "NO TRADES")
        return
    path = C.write_evidence(rid, trades)
    st = C.summarize(trades)
    gates = C.run_gates(rid, C.COST)
    print("=" * 70)
    print(rid, tag, "n=", st["n"], "mean_net=", st["mean_net"], "t=", st["t"],
          "pf=", st["pf"], "wr=", st["wr"], "is_n=", st["is_n"], "oos_n=", st["oos_n"])
    print("  hardened_all_pass=", gates["hardened_all_pass"],
          "| net_edge=", gates["net_edge_1_5x_cost"],
          "tail=", gates["top5_drop_keeps_positive"],
          "is_cov=", gates["is_coverage_pass"],
          "wr_skew=", gates["wr_or_skew_guard"])
    print("  ev=", path)

CRYPTO = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
CRYPTO_EXT = CRYPTO + ["LTCUSDT", "XRPUSDT", "BNBUSDT"]
MEMS = ["DOGEUSDT", "SHIBUSDT"]

# ---------------- R3-MIMO ----------------
def r3_variant(mom_floor=0.0, gate=True, universe=None):
    trades = []
    universe = universe or CRYPTO
    btc = C.load_daily("BTCUSDT", "CRYPTO")
    for sym in universe:
        df = C.load_daily(sym, "CRYPTO")
        close = df["Close"]
        hh = close.rolling(20).max().shift(1)      # prior 20d high
        sma50 = close.rolling(50).mean()
        sma200btc = btc["Close"].rolling(200).mean()
        mom20 = close / close.shift(20) - 1
        breakout = close > hh
        trend = close > sma50
        btc_gate = btc["Close"] > sma200btc
        sig = (breakout & trend & (mom20 > mom_floor)).astype(bool)
        if gate:
            g = btc_gate.reindex(df.index, method="ffill").fillna(False)
            sig = sig & g
        trades += C.build_legs(df, sig, 20, "LONG", C.COST, "R3-MIMO", sym)
    trades.sort(key=lambda t: t["entry_utc"])
    return trades

# ---------------- CRYPTO_BB_BREAKOUT ----------------
def bb_variant(trend_filter=False, mom_floor=0.0, universe=None):
    trades = []
    universe = universe or CRYPTO
    for sym in universe:
        df = C.load_daily(sym, "CRYPTO")
        close = df["Close"]
        mid = close.rolling(20).mean()
        sd = close.rolling(20).std()
        upper = mid + 2 * sd
        sma200 = close.rolling(200).mean()
        mom20 = close / close.shift(20) - 1
        n = len(df)
        idx = df.index
        opens = df["Open"].values
        in_pos = False
        entry_i = None
        for i in range(n):
            c = close.iloc[i]
            u = upper.iloc[i]
            m = mid.iloc[i]
            ok_trend = (not trend_filter) or (pd.notna(sma200.iloc[i]) and c > sma200.iloc[i])
            ok_mom = (not mom_floor) or (pd.notna(mom20.iloc[i]) and mom20.iloc[i] > mom_floor)
            if not in_pos:
                if pd.notna(u) and c > u and ok_trend and ok_mom and i + 1 < n:
                    in_pos = True
                    entry_i = i + 1
            else:
                if pd.notna(m) and c < m and entry_i is not None and entry_i < n:
                    exit_i = i + 1
                    if exit_i >= n:
                        in_pos = False
                        continue
                    e_px = float(opens[entry_i]); x_px = float(opens[exit_i])
                    gross = (x_px / e_px - 1) * 100
                    net = gross - C.COST / 100
                    trades.append({"symbol": sym, "side": "LONG",
                                  "entry_utc": idx[entry_i].strftime("%Y-%m-%dT%H:%M:%S"),
                                  "exit_utc": idx[exit_i].strftime("%Y-%m-%dT%H:%M:%S"),
                                  "entry_px": e_px, "exit_px": x_px,
                                  "gross_pct": round(gross, 4), "net_pct": round(net, 4),
                                  "hold_days": int(max(1, (idx[exit_i] - idx[entry_i]).days)),
                                  "cost_bps_rt": C.COST, "rule": "CRYPTO_BB_BREAKOUT"})
                    in_pos = False
                    entry_i = None
    trades.sort(key=lambda t: t["entry_utc"])
    return trades

# ---------------- MEMECOIN_RSI_REVERSAL ----------------
def meme_rsi_variant(long_only=False, trend_filter=False, rsi_thr=25):
    trades = []
    for sym in MEMS:
        df = C.load_cached("MEMECOIN", sym)
        close = df["Close"]
        r = C.engine.rsi(close, 14)
        sma50 = close.rolling(50).mean()
        sig_long = (r < rsi_thr).astype(bool)
        sig_short = (r > 80).astype(bool)
        sig = sig_long
        if not long_only:
            sig = sig | sig_short
        if trend_filter:
            sig = sig & (close > sma50)
        # combine: signal Long for long entries, short for short entries
        tr = []
        for side, s in (("LONG", sig_long), ("SHORT", sig_short)):
            if long_only and side == "SHORT":
                continue
            if trend_filter:
                s = s & (close > sma50)
            tr += C.build_legs(df, s.astype(bool), 5, side, C.COST, "MEMECOIN_RSI_REVERSAL", sym)
        trades += tr
    trades.sort(key=lambda t: t["entry_utc"])
    return trades

if __name__ == "__main__":
    # R3-MIMO variants
    run("R3-MIMO_v0_declared", r3_variant(), "v0")
    run("R3-MIMO_v1_mom_floor", r3_variant(mom_floor=0.05), "v1")
    run("R3-MIMO_v2_mom_floor10", r3_variant(mom_floor=0.10), "v2")
    run("R3-MIMO_v3_univ_ext", r3_variant(universe=CRYPTO_EXT), "v3_ext")
    run("R3-MIMO_v4_ext_trend", r3_variant(universe=CRYPTO_EXT, trend_filter2=True), "v4_ext_trend") if False else None
    # BB breakout variants
    run("CRYPTO_BB_BREAKOUT_v0", bb_variant(), "v0")
    run("CRYPTO_BB_BREAKOUT_v1_trend", bb_variant(trend_filter=True), "v1")
    run("CRYPTO_BB_BREAKOUT_v2_mom10", bb_variant(mom_floor=0.10), "v2")
    run("CRYPTO_BB_BREAKOUT_v3_univ_ext", bb_variant(universe=CRYPTO_EXT), "v3_ext")
    # meme RSI variants
    run("MEMECOIN_RSI_REVERSAL_v0_both", meme_rsi_variant(), "v0")
    run("MEMECOIN_RSI_REVERSAL_v1_long_only", meme_rsi_variant(long_only=True), "v1")
    run("MEMECOIN_RSI_REVERSAL_v2_long_trend", meme_rsi_variant(long_only=True, trend_filter=True), "v2")
    run("MEMECOIN_RSI_REVERSAL_v3_long_deep", meme_rsi_variant(long_only=True, rsi_thr=20), "v3")
