#!/usr/bin/env python3
"""T-CRYPTO-08 Session VWAP deviation reversion — variant attempt.

Declared rule: fade >2σ deviation from session VWAP on ETH/BTC; exit at z-cross 0
or 120m. Implemented on Binance 1h bars (free), per UTC day anchored at 00:00.
Structural variants: z-threshold 2σ vs 3σ, momentum/regime filter optional.
Enter next bar open; exit next bar open on z-cross or after 120m. Cost floor 40 bps.
"""
import os, sys
sys.path.insert(0, "C:/Users/zerou/AppData/Local/hermes/cache/scratch/oos_fanout_20261205")
import pandas as pd
import numpy as np
import fix_common as C

CACHE_FIX = os.path.join(C.OUTDIR, "cache_fix")

def load_h1(sym):
    p = os.path.join(CACHE_FIX, f"{sym}_1h.csv")
    df = pd.read_csv(p)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.set_index("Date").sort_index()
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    return df

def session_vwap_z(df):
    """Return Series z = (close - sess vwap)/std of (close-vwap) over trailing 24h."""
    day = df.index.normalize()
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    vol = df["Volume"]
    # intra-day cumulative sums (anchor at 00:00)
    pv = (tp * vol).groupby(day).cumsum()
    v = vol.groupby(day).cumsum()
    vwap = pv / v.replace(0, np.nan)
    dev = df["Close"] - vwap
    sd = dev.rolling(24).std()
    z = dev / sd.replace(0, np.nan)
    return z, vwap

def run_variant(sym, zthr, hold_max=2, tag=""):
    df = load_h1(sym)
    z, vwap = session_vwap_z(df)
    idx = df.index
    opens = df["Open"].values
    n = len(df)
    trades = []
    in_pos = False
    entry_i = None
    side = None
    for i in range(n):
        zi = z.iloc[i]
        if pd.isna(zi):
            # exit open position if z is nan? keep holding until exit condition
            pass
        if not in_pos:
            if pd.notna(zi):
                if zi > zthr and i + 1 < n:
                    in_pos = True; entry_i = i + 1; side = "SHORT"
                elif zi < -zthr and i + 1 < n:
                    in_pos = True; entry_i = i + 1; side = "LONG"
        else:
            exit_sig = False
            if pd.notna(zi):
                if side == "SHORT" and zi < 0:
                    exit_sig = True
                elif side == "LONG" and zi > 0:
                    exit_sig = True
            if (i - entry_i) >= hold_max:
                exit_sig = True
            if exit_sig:
                exit_i = i + 1
                if exit_i >= n:
                    break
                e_px = float(opens[entry_i]); x_px = float(opens[exit_i])
                gross = (x_px / e_px - 1) * 100 * (1 if side == "LONG" else -1)
                net = gross - C.COST / 100
                trades.append({"symbol": sym, "side": side,
                              "entry_utc": idx[entry_i].strftime("%Y-%m-%dT%H:%M:%S"),
                              "exit_utc": idx[exit_i].strftime("%Y-%m-%dT%H:%M:%S"),
                              "entry_px": e_px, "exit_px": x_px,
                              "gross_pct": round(gross, 4), "net_pct": round(net, 4),
                              "hold_days": int(max(1, (idx[exit_i] - idx[entry_i]).days)),
                              "cost_bps_rt": C.COST, "rule": "T-CRYPTO-08"})
                in_pos = False
                entry_i = None
    return trades

def main():
    for sym in ["BTCUSDT", "ETHUSDT"]:
        for zthr in (2.0, 3.0):
            trades = run_variant(sym, zthr)
            rid = f"T-CRYPTO-08_{sym}_z{zthr:g}"
            if not trades:
                print(rid, "NO TRADES")
                continue
            path = C.write_evidence(rid, trades)
            st = C.summarize(trades)
            gates = C.run_gates(rid, C.COST)
            print("=" * 70)
            print(rid, "n=", st["n"], "mean_net=", st["mean_net"], "t=", st["t"],
                  "pf=", st["pf"], "wr=", st["wr"], "is_n=", st["is_n"], "oos_n=", st["oos_n"])
            print("  hardened_all_pass=", gates["hardened_all_pass"],
                  "| net_edge=", gates["net_edge_1_5x_cost"],
                  "tail=", gates["top5_drop_keeps_positive"],
                  "is_cov=", gates["is_coverage_pass"],
                  "wr_skew=", gates["wr_or_skew_guard"])
            print("  ev=", path)

if __name__ == "__main__":
    main()
