#!/usr/bin/env python3
"""FX structural-fix candidates for the OOS-hunt battery.

Every strategy returns list[engine.Trade]; fills at next-bar open on CLOSED bars;
FOREX cost floor 25 bps RT. Reuses engine loaders (get_series) + candidates helpers.
PAPER-ONLY.
"""
import os, math
import numpy as np
import pandas as pd

from fx_lib import (COST_FX, FX_PAIRS, FX4, FX7, load_fx, OOS_START)
import engine
from engine import Trade, sma, rsi, atr

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FIX = os.path.join(HERE, "cache_fix")


def _read_fred(fn, col="value"):
    p = os.path.join(CACHE_FIX, fn)
    s = pd.read_csv(p, index_col=0, parse_dates=True)[col]
    return s.sort_index()


# =====================================================================
# FX-02 / HERMES-02-RULE / FX-02-FULLHIST  — zscore_200d_fade family
# =====================================================================
def zscore_fade(pairs=None, z_entry=2.0, z_exit=0.3, max_bars=10,
                trend_gate=False, trend_slope=0.03, confirm2=False, rule="FX-02"):
    pairs = pairs or FX4
    trades = []
    for sym in pairs:
        df = load_fx(sym)
        if df is None or len(df) < 260:
            continue
        c = df["Close"]; sma200 = sma(c, 200); std200 = c.rolling(200).std()
        z = (c - sma200) / std200
        flat = None
        if trend_gate:
            sm200 = sma200 / sma200.shift(63) - 1.0
            flat = sm200.abs() < trend_slope
        i = 200
        n = len(df)
        while i < n - 1:
            zi = z.iloc[i]
            if not np.isfinite(zi):
                i += 1; continue
            if trend_gate and not bool(flat.iloc[i]):
                i += 1; continue
            if confirm2 and (not np.isfinite(z.iloc[i-1]) or not (abs(z.iloc[i-1]) >= z_entry)):
                i += 1; continue
            if zi < -z_entry:
                side = 1
            elif zi > z_entry:
                side = -1
            else:
                i += 1; continue
            entry_dt = df.index[i+1]; entry_px = df["Open"].iloc[i+1]
            exit_px = None; exit_dt = None
            for j in range(i+1, min(i+1+max_bars, n)):
                zj = z.iloc[j]
                cond = (abs(zj) < z_exit) if np.isfinite(zj) else False
                if cond:
                    exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]; break
            if exit_px is None:
                j = min(i+1+max_bars, n) - 1
                exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG" if side > 0 else "SHORT",
                                entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
            i = j + 1
    return trades


# =====================================================================
# FX-06 usdjpy_risk_proxy — VIX condition added via FRED VIXCLS
# =====================================================================
def usdjpy_risk(use_vix=True, vix_th=20.0, max_bars=5, rule="FX-06"):
    jpy = load_fx("USDJPY=X"); spy = load_fx("SPY") if False else None
    if jpy is None:
        return []
    # SPY from EQUITY cache
    import engine as _e
    spy = _e.get_series("EQUITY", "SPY")
    if spy is None:
        return []
    spy5 = (spy["Close"].pct_change(5)).reindex(jpy.index, method="ffill")
    sig_short = spy5 < -0.03
    if use_vix:
        vix = _read_fred("vixclos_daily.csv")
        v = vix.reindex(jpy.index, method="ffill")
        sig_short = sig_short & (v > vix_th)
    sig_short = sig_short.fillna(False)
    trades = []
    i = 10; n = len(jpy)
    while i < n - 1:
        if not bool(sig_short.iloc[i]):
            i += 1; continue
        entry_dt = jpy.index[i+1]; entry_px = jpy["Open"].iloc[i+1]
        j = min(i+1+max_bars, n) - 1
        exit_px = jpy["Close"].iloc[j]; exit_dt = jpy.index[j]
        trades.append(Trade("USDJPY=X", "SHORT", entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
        i = j + 1
    return trades


# =====================================================================
# FX-01 / FX_CARRY_LONG_HIGH_YIELD — carry via FRED 10y yields
# =====================================================================
# pair -> (non-USD currency, side_to_be_long_foreign)
CARRY_PAIRS = {
    "EURUSD=X": ("DE", "LONG"), "GBPUSD=X": ("GB", "LONG"),
    "AUDUSD=X": ("AU", "LONG"), "NZDUSD=X": ("NZ", "LONG"),
    "USDJPY=X": ("JP", "SHORT"), "USDCAD=X": ("CA", "SHORT"),
    "USDCHF=X": ("CH", "SHORT"),
}
CURRENCY_ORDER = ["DE","JP","GB","AU","CA","NZ","CH"]
CURRENCY_PAIR = {"DE":"EURUSD=X","JP":"USDJPY=X","GB":"GBPUSD=X","AU":"AUDUSD=X",
                 "CA":"USDCAD=X","NZ":"NZDUSD=X","CH":"USDCHF=X"}
CURRENCY_SIDE = {"DE":"LONG","JP":"SHORT","GB":"LONG","AU":"LONG","CA":"SHORT",
                 "NZ":"LONG","CH":"SHORT"}


def _monthly_yield_panel():
    m = None
    for cc in CURRENCY_ORDER:
        fn = {"DE":"yield_de10y_monthly.csv","JP":"yield_jp10y_monthly.csv",
              "GB":"yield_gb10y_monthly.csv","AU":"yield_au10y_monthly.csv",
              "CA":"yield_ca10y_monthly.csv","NZ":"yield_nz10y_monthly.csv",
              "CH":"yield_ch10y_monthly.csv"}[cc]
        s = _read_fred(fn)
        s.name = cc
        m = s if m is None else pd.concat([m, s], axis=1)
    m = m.ffill()
    us = _read_fred("dgs10_daily.csv")
    usm = us.resample("ME").last().ffill()
    return m, usm


def carry_topk(k=2, rule="FX-01", use_prev_month=True, years=None):
    m, usm = _monthly_yield_panel()
    # align by (year, month) tuples: m is first-of-month, usm is month-end
    m_by = {}
    for ts, row in m.iterrows():
        m_by[(ts.year, ts.month)] = {cc: float(v) for cc, v in row.items() if pd.notna(v)}
    us_by = {}
    for ts, v in usm.items():
        if pd.notna(v):
            us_by[(ts.year, ts.month)] = float(v)
    trades = []
    return carry_from_rate_panel(m_by, us_by, k=k, rule=rule, use_prev_month=use_prev_month)


def carry_from_rate_panel(rate_by, us_by, k=2, rule="FX-01", use_prev_month=True):
    """Generic monthly carry: rate_by[(y,m)][cc], us_by[(y,m)] (US funding rate)."""
    trades = []
    eur = load_fx("EURUSD=X")
    if eur is None:
        return []
    months = sorted(set((d.year, d.month) for d in eur.index))
    for (y, mo) in months:
        sub = eur.index[(eur.index.year == y) & (eur.index.month == mo)]
        if len(sub) < 5:
            continue
        dec_dt = sub[-1]
        if use_prev_month:
            py, pm = (y-1, 12) if mo == 1 else (y, mo-1)
        else:
            py, pm = y, mo
        key = (py, pm)
        if key not in us_by:
            continue
        diff = {}
        for cc in CURRENCY_ORDER:
            yld = rate_by.get(key, {}).get(cc)
            usy = us_by.get(key)
            if yld is None or usy is None:
                continue
            diff[cc] = yld - usy
        if len(diff) < 2:
            continue
        top = sorted(diff, key=diff.get, reverse=True)[:k]
        after = eur.index[eur.index > dec_dt]
        if len(after) < 22:
            continue
        mon_in = after[0]
        mon_out = after[21]
        for cc in top:
            pair = CURRENCY_PAIR[cc]
            side = CURRENCY_SIDE[cc]
            df = load_fx(pair)
            if df is None:
                continue
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(pair, side, mon_in, mon_out, ep, xp, COST_FX, rule))
    return trades


def _monthly_shortrate_panel():
    m = None
    for cc in CURRENCY_ORDER:
        fn = {"DE":"rate_de3m_monthly.csv","JP":"rate_jp3m_monthly.csv",
              "GB":"rate_gb3m_monthly.csv","AU":"rate_au3m_monthly.csv",
              "CA":"rate_ca3m_monthly.csv","NZ":"rate_nz3m_monthly.csv",
              "CH":"rate_ch3m_monthly.csv"}[cc]
        s = _read_fred(fn)
        s.name = cc
        m = s if m is None else pd.concat([m, s], axis=1)
    m = m.ffill()
    us = _read_fred("dff_daily.csv")
    usm = us.resample("ME").last().ffill()
    # first-of-month keys
    m_by = {}
    for ts, row in m.iterrows():
        m_by[(ts.year, ts.month)] = {cc: float(v) for cc, v in row.items() if pd.notna(v)}
    us_by = {}
    for ts, v in usm.items():
        if pd.notna(v):
            us_by[(ts.year, ts.month)] = float(v)
    return m_by, us_by


def carry_shortrate(k=2, rule="FX-01_shortrate"):
    m_by, us_by = _monthly_shortrate_panel()
    return carry_from_rate_panel(m_by, us_by, k=k, rule=rule)


# =====================================================================
# FX-08 triangular_relative_value (daily, EURUSD/GBPUSD/EURGBP)
# =====================================================================
def triangular_rel_value(dev_entry=0.005, dev_exit=0.001, max_bars=3, rule="FX-08"):
    eur = load_fx("EURUSD=X"); gbp = load_fx("GBPUSD=X"); eur_gbp = load_fx("EURGBP=X")
    if eur is None or gbp is None or eur_gbp is None:
        return []
    # join on EURGBP calendar
    imp = (eur["Close"] / gbp["Close"]).reindex(eur_gbp.index, method="ffill")
    act = eur_gbp["Close"]
    dev = act / imp - 1.0
    trades = []
    i = 10; n = len(eur_gbp)
    while i < n - 1:
        di = dev.iloc[i]
        if not np.isfinite(di) or abs(di) < dev_entry:
            i += 1; continue
        side = -1 if di > 0 else 1   # short if expensive, long if cheap
        entry_dt = eur_gbp.index[i+1]; entry_px = eur_gbp["Open"].iloc[i+1]
        exit_px = None; exit_dt = None
        for j in range(i+1, min(i+1+max_bars, n)):
            dj = dev.iloc[j]
            if np.isfinite(dj) and abs(dj) < dev_exit:
                exit_px = eur_gbp["Close"].iloc[j]; exit_dt = eur_gbp.index[j]; break
        if exit_px is None:
            j = min(i+1+max_bars, n) - 1
            exit_px = eur_gbp["Close"].iloc[j]; exit_dt = eur_gbp.index[j]
        trades.append(Trade("EURGBP=X", "LONG" if side > 0 else "SHORT",
                            entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
        i = j + 1
    return trades


# =====================================================================
# FX-05 cot_extreme_fade — currency-futures-only (component decomposition)
# =====================================================================
COT_FX = {
    232741: ("AUDUSD=X", 1),   # Australian Dollar
    96742: ("GBPUSD=X", 1),    # British Pound
    99741: ("EURUSD=X", 1),    # Euro FX
    97741: ("USDJPY=X", 1),    # Japanese Yen
}

def cot_currency_fade(rule="FX-05", win=156, hold=20, lag_days=3, percentile=0.90):
    cot_path = os.path.join(r"C:/Users/zerou/fte_repo", "reports", "cftc_cot_snapshot.csv")
    cot = pd.read_csv(cot_path, parse_dates=["date"])
    trades = []
    for (code, _), g in cot.groupby(["code", "market"]):
        if code not in COT_FX:
            continue
        pair, sign = COT_FX[code]
        px = load_fx(pair)
        if px is None:
            continue
        g = g.sort_values("date").copy()
        oi = g["open_interest_all"].replace(0, np.nan)
        g["spec_pct"] = (g["noncomm_positions_long_all"] - g["noncomm_positions_short_all"]) / oi
        sig = g.set_index("date")["spec_pct"].dropna()
        pct = sig.rolling(win).apply(lambda w: float((w <= w[-1]).mean()), raw=True).dropna()
        cal = px.index
        busy_until = None
        for dt, p in pct.items():
            if p >= percentile:
                direction = -1
            elif p <= 1 - percentile:
                direction = 1
            else:
                continue
            direction *= sign
            start = dt + pd.Timedelta(days=lag_days)
            i = int(np.searchsorted(cal.values, np.datetime64(start), side="right"))
            if i >= len(cal) or i + hold >= len(cal):
                continue
            if busy_until is not None and cal[i] <= busy_until:
                continue
            entry_px = float(px["Open"].iloc[i]); exit_px = float(px["Open"].iloc[i+hold])
            if not (entry_px > 0 and exit_px > 0):
                continue
            trades.append(Trade(pair, "LONG" if direction > 0 else "SHORT",
                                cal[i], cal[i+hold], entry_px, exit_px, COST_FX, rule))
            busy_until = cal[i+hold]
    return trades


# =====================================================================
# RSI(2) mean-reversion family
# =====================================================================
def rsi2_rev(pairs=None, entry_long=10.0, exit_hi=90.0, exit_lo=None,
             max_bars=20, rule="HERMES-01"):
    pairs = pairs or FX7
    trades = []
    for sym in pairs:
        df = load_fx(sym)
        if df is None or len(df) < 20:
            continue
        r2 = rsi(df["Close"], 2)
        n = len(df)
        i = 20
        while i < n - 1:
            ri = r2.iloc[i]
            if not np.isfinite(ri) or ri >= entry_long:
                i += 1; continue
            entry_dt = df.index[i+1]; entry_px = df["Open"].iloc[i+1]
            exit_px = None; exit_dt = None
            for j in range(i+1, min(i+1+max_bars, n)):
                rj = r2.iloc[j]
                cond = (np.isfinite(rj) and rj > exit_hi)
                if exit_lo is not None:
                    cond = cond or (np.isfinite(rj) and rj < exit_lo)
                if cond:
                    exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]; break
            if exit_px is None:
                j = min(i+1+max_bars, n) - 1
                exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG", entry_dt, exit_dt, entry_px, exit_px,
                                COST_FX, rule))
            i = j + 1
    return trades


def connors_rsi2(pairs=None, hold=2, rule="FOREX_CONNORS_RSI2"):
    pairs = pairs or ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X","USDCAD=X"]
    trades = []
    for sym in pairs:
        df = load_fx(sym)
        if df is None or len(df) < 20:
            continue
        r2 = rsi(df["Close"], 2)
        n = len(df); i = 20
        while i < n - 1:
            ri = r2.iloc[i]
            if not np.isfinite(ri):
                i += 1; continue
            if ri < 5:
                side = 1
            elif ri > 95:
                side = -1
            else:
                i += 1; continue
            entry_dt = df.index[i+1]; entry_px = df["Open"].iloc[i+1]
            j = min(i+1+hold, n) - 1
            exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG" if side > 0 else "SHORT",
                                entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
            i = j + 1
    return trades


# =====================================================================
# FOREX_EURUSD_TREND — SMA50/200 trend
# =====================================================================
def eurusd_trend(rule="FOREX_EURUSD_TREND"):
    df = load_fx("EURUSD=X")
    if df is None:
        return []
    c = df["Close"]
    pos = ((c > sma(c, 50)) & (c > sma(c, 200))).astype(float)
    from fx_lib import _pos_trades
    return _pos_trades(df, "EURUSD=X", pos, rule)


def fx09_month_end_rebalance(rule="FX-09"):
    """r_fx09: fade the last-2-day USD move into month end (2d) on EURUSD/GBPUSD."""
    trades = []
    for sym in ["EURUSD=X", "GBPUSD=X"]:
        df = load_fx(sym)
        if df is None:
            continue
        idx = df.index
        s = pd.Series(False, index=idx)
        ym = pd.Series([(d.year, d.month) for d in idx], index=idx)
        for m, g in ym.groupby(ym):
            days = list(g.index)
            for d in days[:3] + days[-3:]:
                s.loc[d] = True
        usd_move = -df["Close"].pct_change(2)
        sig_long = s & (usd_move > 0)
        sig_short = s & (usd_move < 0)
        n = len(df); i = 10
        while i < n - 1:
            if bool(sig_long.iloc[i]):
                side = 1
            elif bool(sig_short.iloc[i]):
                side = -1
            else:
                i += 1; continue
            entry_dt = df.index[i+1]; entry_px = df["Open"].iloc[i+1]
            j = min(i+1+2, n) - 1
            exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG" if side > 0 else "SHORT",
                                entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
            i = j + 1
    return trades


def fx10_doji_break(rule="FX-10"):
    """r_fx10: doji at 20d extreme -> trade break of its range, stop 1.5 ATR, 3d."""
    trades = []
    for sym in ["EURUSD=X", "AUDUSD=X", "USDJPY=X"]:
        df = load_fx(sym)
        if df is None:
            continue
        h = df["High"]; l = df["Low"]; o = df["Open"]; c = df["Close"]
        rng = h - l
        doji = (c - o).abs() < 0.15 * rng
        at_hi = h >= h.rolling(20).max()
        at_lo = l <= l.rolling(20).min()
        a = atr(df)
        n = len(df); i = 21
        while i < n - 1:
            if bool((doji & at_lo).iloc[i]):
                side = 1
            elif bool((doji & at_hi).iloc[i]):
                side = -1
            else:
                i += 1; continue
            entry_dt = df.index[i+1]; entry_px = df["Open"].iloc[i+1]
            aa = a.iloc[i]
            stop = entry_px - side * 1.5 * aa if np.isfinite(aa) else None
            exit_px = None; exit_dt = None
            for j in range(i+1, min(i+1+3, n)):
                hi_j, lo_j, cl_j = h.iloc[j], l.iloc[j], c.iloc[j]
                if side > 0:
                    if stop is not None and lo_j <= stop:
                        exit_px, exit_dt = stop, df.index[j]; break
                else:
                    if stop is not None and hi_j >= stop:
                        exit_px, exit_dt = stop, df.index[j]; break
            if exit_px is None:
                j = min(i+1+3, n) - 1
                exit_px, exit_dt = c.iloc[j], df.index[j]
            trades.append(Trade(sym, "LONG" if side > 0 else "SHORT",
                                entry_dt, exit_dt, entry_px, exit_px, COST_FX, rule))
            i = j + 1
    return trades


# =====================================================================
# CH-A3 month_end_fx_long_7pairs
# =====================================================================
def month_end_fx_long(rule="CH-A3"):
    trades = []
    for sym in FX7:
        df = load_fx(sym)
        if df is None:
            continue
        idx = df.index
        months = sorted(set((d.year, d.month) for d in idx))
        for (y, mo) in months:
            sub = idx[(idx.year == y) & (idx.month == mo)]
            if len(sub) < 5:
                continue
            last = sub[-1]
            nxt = idx[idx > last]
            if len(nxt) < 2:
                continue
            first = nxt[0]; second = nxt[1]
            i0 = idx.get_loc(first); i1 = idx.get_loc(second)
            entry_px = df["Open"].iloc[i0]; exit_px = df["Close"].iloc[i1]
            trades.append(Trade(sym, "LONG", first, second, entry_px, exit_px, COST_FX, rule))
    return trades


# =====================================================================
# CH-B3 tsmom_12_1_fx
# =====================================================================
def tsmom_12_1(pairs=None, rule="CH-B3"):
    pairs = pairs or FX7
    trades = []
    for sym in pairs:
        df = load_fx(sym)
        if df is None:
            continue
        idx = df.index
        months = sorted(set((d.year, d.month) for d in idx))
        closes_by_month = {}
        for (y, mo) in months:
            sub = idx[(idx.year == y) & (idx.month == mo)]
            closes_by_month[(y, mo)] = (sub[-1], df.loc[sub[-1], "Close"])
        mlist = sorted(closes_by_month.keys())
        for k in range(13, len(mlist)):
            ym = mlist[k]
            ym1 = mlist[k-1]
            ym13 = mlist[k-13]
            p1 = closes_by_month[ym1][1]; p13 = closes_by_month[ym13][1]
            if not (p1 > 0 and p13 > 0):
                continue
            mom = p1 / p13 - 1.0
            if mom == 0:
                continue
            side = "LONG" if mom > 0 else "SHORT"
            # enter at first session of month mlist[k+1], exit at first session of month mlist[k+2]
            if k + 2 >= len(mlist):
                continue
            nxtm = mlist[k+1]; nxt2 = mlist[k+2]
            d_in = closes_by_month[ym][0]
            first_in = idx[idx > d_in]
            if len(first_in) == 0:
                continue
            mon_in = first_in[0]
            # advance: first session of month nxt2
            sub2 = idx[(idx.year == nxt2[0]) & (idx.month == nxt2[1])]
            if len(sub2) == 0:
                continue
            mon_out = sub2[0]
            i0 = idx.get_loc(mon_in); i1 = idx.get_loc(mon_out)
            entry_px = df["Open"].iloc[i0]; exit_px = df["Open"].iloc[i1]
            trades.append(Trade(sym, side, mon_in, mon_out, entry_px, exit_px, COST_FX, rule))
    return trades


# =====================================================================
# CH-B5 fx_cs_mom_ccy_space_12_1_top3_bottom3
# =====================================================================
def fx_cs_mom(rule="CH-B5"):
    # currency -> (pair, side where pair LONG == long currency)
    ccy = {
        "EUR": ("EURUSD=X", "LONG"), "GBP": ("GBPUSD=X", "LONG"),
        "AUD": ("AUDUSD=X", "LONG"), "NZD": ("NZDUSD=X", "LONG"),
        "JPY": ("USDJPY=X", "SHORT"), "CAD": ("USDCAD=X", "SHORT"),
        "CHF": ("USDCHF=X", "SHORT"),
    }
    frames = {}
    for cc, (pair, _) in ccy.items():
        df = load_fx(pair)
        if df is not None:
            frames[cc] = df
    if "EUR" not in frames:
        return []
    base = frames["EUR"]
    idx = base.index
    months = sorted(set((d.year, d.month) for d in idx))
    closes_by_month = {}
    for (y, mo) in months:
        sub = idx[(idx.year == y) & (idx.month == mo)]
        closes_by_month[(y, mo)] = sub[-1]
    mlist = sorted(closes_by_month.keys())
    trades = []
    for k in range(13, len(mlist) - 1):
        ym1 = mlist[k-1]; ym13 = mlist[k-13]
        mom = {}
        for cc, df in frames.items():
            try:
                c1 = df.loc[closes_by_month[ym1], "Close"]
                c13 = df.loc[closes_by_month[ym13], "Close"]
            except KeyError:
                continue
            if not (c1 > 0 and c13 > 0):
                continue
            r = c1 / c13 - 1.0
            # currency return vs USD: LONG side of pair == long currency -> same sign; else negate
            sign = 1 if ccy[cc][1] == "LONG" else -1
            mom[cc] = sign * r
        if len(mom) < 6:
            continue
        ranked = sorted(mom, key=mom.get, reverse=True)
        top3 = ranked[:3]; bot3 = ranked[-3:]
        # entry at first session of next month
        d_in = closes_by_month[mlist[k]]
        first_in = idx[idx > d_in]
        if len(first_in) == 0 or k + 2 >= len(mlist):
            continue
        mon_in = first_in[0]
        nxt2 = mlist[k+2]
        sub2 = idx[(idx.year == nxt2[0]) & (idx.month == nxt2[1])]
        if len(sub2) == 0:
            continue
        mon_out = sub2[0]
        for cc in top3 + bot3:
            pair = ccy[cc][0]; df = frames[cc]
            side = "LONG" if cc in top3 else "SHORT"
            i0 = df.index.get_loc(mon_in); i1 = df.index.get_loc(mon_out)
            entry_px = df["Open"].iloc[i0]; exit_px = df["Open"].iloc[i1]
            trades.append(Trade(pair, side, mon_in, mon_out, entry_px, exit_px,
                                COST_FX, rule))
    return trades
