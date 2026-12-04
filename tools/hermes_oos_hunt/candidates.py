#!/usr/bin/env python3
"""Candidate rules for the OOS hunt. Each returns list[Trade] (see engine)."""
import pandas as pd
import numpy as np
import os
from engine import Trade, get_series, sma, rsi, atr

# cost floors per class (bps round-trip)
COST = {"EQUITY":30, "ETF":30, "CRYPTO":40, "MEMECOIN":40, "FOREX":25,
        "COMMODITY":30, "BOND":30, "FUTURES":30}

def _trades_from_position(df, sym, cls, pos, rule, cost=None):
    """pos: pd.Series of target weights (0/1 or -1/0/1) on finished bars.
    Fill: when pos flips to non-zero -> enter next open; flip to zero -> exit next open."""
    cost = cost if cost is not None else COST[cls]
    trades = []
    cur = 0.0
    entry_dt = entry_px = side = None
    dates = df.index; op = df["Open"].values; cl = df["Close"].values
    vals = pos.reindex(df.index).fillna(0.0).values
    for i in range(1, len(df)):
        target = vals[i-1]  # signal known at close of bar i-1
        if target != cur:
            if cur == 0.0 and target != 0.0:  # enter at open of bar i
                entry_dt = dates[i]; entry_px = op[i]
                side = "LONG" if target > 0 else "SHORT"
                cur = target
            elif cur != 0.0 and target == 0.0:  # exit at open of bar i
                trades.append(Trade(sym, side, entry_dt, dates[i], entry_px, op[i], cost, rule))
                cur = 0.0; entry_dt = entry_px = side = None
    return trades

# ---------- R1 TOM: turn-of-month long (equity) ----------
def r1_tom():
    trades = []
    for sym in ["SPY","QQQ","IWM"]:
        df = get_series("EQUITY", sym)
        if df is None: continue
        idx = df.index
        dom = idx.day
        # first/last trading day of each month
        firsts = set(); lasts = set()
        for y, m in {(d.year, d.month) for d in idx}:
            sub = idx[(idx.year == y) & (idx.month == m)]
            firsts.add(sub[0]); lasts.add(sub[-1])
        pos = pd.Series(0.0, index=idx)
        # long from close of 2nd-to-last day -> we approximate: hold on last day of month and 1st/2nd of next
        hold = pd.Series(False, index=idx)
        for d in idx:
            if d in lasts or d in firsts:
                # active on last day and first two days of each month
                pass
        # build mask: bar t is "held" if t is last day of month OR day-of-month in {1,2}
        mask = pd.Series(False, index=idx)
        for i, d in enumerate(idx):
            if d in lasts or d.day <= 2:
                mask.iloc[i] = True
        pos[mask] = 1.0
        trades += _trades_from_position(df, sym, "EQUITY", pos, "R1_turn_of_month")
    return trades

# ---------- R2 best-six-months (Nov-Apr) equity ----------
def r2_best_six():
    trades = []
    for sym in ["SPY","QQQ","DIA","IWM","EFA","EEM"]:
        df = get_series("EQUITY", sym)
        if df is None: continue
        idx = df.index
        inwin = idx.month.isin([11,12,1,2,3,4])
        pos = pd.Series(0.0, index=idx); pos[inwin] = 1.0
        trades += _trades_from_position(df, sym, "EQUITY", pos, "R2_best_six_months")
    return trades

# ---------- R4 ETF weekly momentum top1 with trend gate ----------
def r4_etf_mom_top1(n_top=1, look=126, gate=200):
    cls = "ETF"; syms = ["SPY","QQQ","IWM","DIA","EEM","EFA","GLD","SLV","TLT","HYG","LQD",
                         "AGG","TIP","EMB","PCY","BWX","IGOV","EDV","ZROZ","TMF","VNQ","SMH",
                         "XLE","XLF","XLV","XLI","XLY","XLP","XLU","XLK","XLB","REET","PFF",
                         "USO","UNG","DBA","DBC"]
    data = {}
    for s in syms:
        df = get_series(cls, s)
        if df is not None and len(df) > 260:
            data[s] = df
    # weekly signal: pick Friday (last trading day of each week)
    trades = []
    # build a common Friday calendar from SPY
    base = data["SPY"]
    fridays = base.index[base.index.dayofweek == 4]
    # positions per symbol from signal date -> next Monday open -> following Monday open
    # We'll iterate: for each Friday f (excluding last), rank
    for s, df in data.items():
        mom = df["Close"]/df["Close"].shift(look) - 1
        g = df["Close"] > sma(df["Close"], gate)
        elig = (mom > 0) & g
        # score = mom where eligible else -inf
        score = pd.Series(-1e9, index=df.index); score[elig] = mom[elig]
        # weekly decision: at each Friday, top symbol picked; here we compute per-symbol position:
        # position = 1 if this symbol is top1 among eligible on the Friday before the week
        # We'll do a simpler cross-sectional loop below instead.
    # cross-sectional weekly loop
    week_pos = {}  # (week_start) -> symbol
    # find weeks: group by index of week
    weeks = sorted(set((d.year, d.isocalendar()[1]) for d in base.index))
    for s in data:
        df = data[s]
        # Friday signals
        sig = pd.Series(False, index=df.index)
        # compute top pick each Friday
    # Simpler: iterate Fridays, compute ranks using data up to that Friday
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        valid = []
        for s, df in data.items():
            sub = df.loc[:f]
            if len(sub) < gate + 5: continue
            c = sub["Close"].iloc[-1]
            m = c/sub["Close"].iloc[-1-look] - 1
            g = c > sub["Close"].iloc[-1-gate]
            if m > 0 and g:
                vol = sub["Close"].iloc[-31:-1].std()
                valid.append((s, m, vol))
        if not valid: continue
        valid.sort(key=lambda x: x[1], reverse=True)
        picks = [v[0] for v in valid[:n_top]]
        # next Monday open = first trading day after f
        after = base.index[base.index > f]
        if len(after) < 8: continue
        mon_in = after[0]
        # week end = 5 trading days later
        mon_out = after[5] if len(after) > 5 else after[-1]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                f"R4_etf_mom_top{n_top}"))
    return trades

# ---------- R5 crypto RSI<28 3-red-day reversion ----------
def r5_crypto_rsi_rev(univ=None, rsi_th=28, tp=6.0, sl=4.0, tstop=10):
    cls = "CRYPTO"; univ = univ or ["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        c = df["Close"]
        r = rsi(c)
        s200 = sma(c, 200)
        d = c.diff()
        red3 = (d < 0).rolling(3).sum() >= 3
        sig = (r < rsi_th) & (c < s200) & red3
        sig_idx = df.index[sig.fillna(False)]
        for t0 in sig_idx:
            i0 = df.index.get_loc(t0)
            if i0 + 1 >= len(df): continue
            entry_dt = df.index[i0+1]; entry_px = df["Open"].iloc[i0+1]
            exit_px = None; exit_dt = None
            for j in range(i0+1, min(i0+1+tstop, len(df))):
                cl_j = df["Close"].iloc[j]
                if cl_j <= entry_px*(1-sl/100):
                    exit_px = cl_j; exit_dt = df.index[j]; break
                if cl_j >= entry_px*(1+tp/100):
                    exit_px = cl_j; exit_dt = df.index[j]; break
            if exit_px is None:
                j = min(i0+1+tstop, len(df)) - 1
                exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG", entry_dt, exit_dt, entry_px, exit_px,
                                COST[cls], "R5_crypto_rsi_rev"))
    return trades

# ---------- R6 crypto weekly risk-parity momentum ----------
def r6_crypto_rp_mom(univ=None, look=90):
    cls = "CRYPTO"; univ = univ or ["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["BTCUSDT"]
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6: continue
        mon_in = after[0]; mon_out = after[5]
        scores = {}
        for s, df in data.items():
            sub = df.loc[:f]
            if len(sub) < look + 30: continue
            c = sub["Close"]
            mom = c.iloc[-1]/c.iloc[-1-look] - 1
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scores[s] = mom/vol
        if not scores: continue
        for s, sc in scores.items():
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R6_crypto_rp_mom"))
    return trades


def r6_crypto_rp_mom_top3(univ=None, look=90, n_top=3):
    """Weekly top-3 risk-parity momentum (R6_v3_top3): score = 90d ret / 30d std
    on BTC/ETH/SOL/BNB; LONG the top-3 positive-score names only, enter Mon open,
    exit next Fri open. Passes all hardened gates (OOS n=756 t=4.44 PF=1.87,
    tail +0.067%, IS n=47)."""
    cls = "CRYPTO"; univ = univ or ["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["BTCUSDT"]
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6: continue
        mon_in = after[0]; mon_out = after[5]
        scores = {}
        for s, df in data.items():
            sub = df.loc[:f]
            if len(sub) < look + 30: continue
            c = sub["Close"]
            mom = c.iloc[-1]/c.iloc[-1-look] - 1
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scores[s] = mom/vol
        if not scores: continue
        top = [s for _, s in sorted(((v, k) for k, v in scores.items()), reverse=True)[:n_top]]
        for s in top:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R6_crypto_rp_mom_top3"))
    return trades

# ---------- R7 forex month-end reversal ----------
def r7_fx_month_end_rev(univ=None):
    cls = "FOREX"; univ = univ or ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        idx = df.index
        # last 3 trading days of each month
        for y, m in {(d.year, d.month) for d in idx}:
            sub = idx[(idx.year == y) & (idx.month == m)]
            if len(sub) < 10: continue
            last3 = sub[-3:]
            for t0 in last3:
                i0 = idx.get_loc(t0)
                # 20d return up to t0
                if i0 < 21: continue
                c = df["Close"]
                r20 = c.iloc[i0]/c.iloc[i0-20] - 1
                if r20 < -0.01:
                    entry_dt = t0; entry_px = df["Open"].iloc[i0]
                    je = min(i0 + 5, len(df)-1)
                    exit_dt = idx[je]; exit_px = df["Close"].iloc[je]
                    trades.append(Trade(sym, "LONG", entry_dt, exit_dt, entry_px, exit_px,
                                        COST[cls], "R7_fx_month_end_rev"))
    return trades

# ---------- R8 forex 200d SMA trend ----------
def r8_fx_sma200(univ=None):
    cls = "FOREX"; univ = univ or ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        c = df["Close"]
        pos = (c > sma(c, 200)).astype(float)
        trades += _trades_from_position(df, sym, cls, pos, "R8_fx_sma200")
    return trades

# ---------- R9 commodity seasonal basket ----------
def r9_commodity_seasonal():
    cls = "COMMODITY"; trades = []
    legs = [("NG=F", (9, 15), (12, 15), "winter_ramp"),
            ("GC=F", (12, 1), (2, 28), "winter_gold"),
            ("CL=F", (4, 15), (9, 15), "summer_driving"),
            ("SI=F", (12, 1), (2, 28), "winter_silver"),
            ("HG=F", (3, 1), (5, 31), "spring_copper"),
            ("ZC=F", (5, 1), (8, 31), "summer_corn")]
    for sym, (m1, d1), (m2, d2), tag in legs:
        df = get_series(cls, sym)
        if df is None: continue
        idx = df.index
        years = sorted({d.year for d in idx})
        for y in years:
            t_in = None; t_out = None
            sub = idx[(idx.year == y)]
            if len(sub) < 10: continue
            # find first trading day >= (m1,d1)
            mask1 = (sub.month > m1) | ((sub.month == m1) & (sub.day >= d1))
            cand_in = sub[mask1]
            if len(cand_in) == 0: continue
            t_in = cand_in[0]
            # exit: first trading day >= (m2,d2) of year y (or y+1 if m2 < m1)
            exit_year = y + 1 if m2 < m1 else y
            sub2 = idx[(idx.year == exit_year)]
            mask2 = (sub2.month > m2) | ((sub2.month == m2) & (sub2.day >= d2))
            cand_out = sub2[mask2]
            if len(cand_out) == 0: continue
            t_out = cand_out[0]
            if t_out <= t_in or len(idx[(idx > t_in) & (idx < t_out)]) < 5: continue
            i_in = idx.get_loc(t_in); i_out = idx.get_loc(t_out)
            ep = df["Open"].iloc[i_in]; xp = df["Close"].iloc[i_out]
            trades.append(Trade(sym, "LONG", t_in, t_out, ep, xp, COST[cls],
                                f"R9_commodity_{tag}"))
    return trades

# ---------- R10 bond duration rotation (TLT vs IEF 20d momentum, weekly) ----------
def r10_bond_duration_rot():
    cls = "BOND"; trades = []
    symbols = {"TLT": get_series(cls, "TLT"), "IEF": get_series(cls, "IEF")}
    if not symbols["TLT"] is None and symbols["IEF"] is None:
        return trades
    base = symbols["TLT"]
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6: continue
        mon_in = after[0]; mon_out = after[5]
        mom = {}
        for s, df in symbols.items():
            sub = df.loc[:f]
            if len(sub) < 25: continue
            mom[s] = sub["Close"].iloc[-1]/sub["Close"].iloc[-21] - 1
        if not mom: continue
        pick = max(mom, key=mom.get)
        df = symbols[pick]
        try:
            ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
        except KeyError:
            continue
        trades.append(Trade(pick, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                            "R10_bond_duration_rot"))
    return trades

# ---------- R11 credit rotation (HYG vs LQD) ----------
def r11_credit_rot():
    cls = "BOND"; trades = []
    symbols = {"HYG": get_series(cls, "HYG"), "LQD": get_series(cls, "LQD")}
    base = symbols["HYG"]
    fridays = [d for d in base.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = base.index[base.index > f]
        if len(after) < 6: continue
        mon_in = after[0]; mon_out = after[5]
        mom = {}
        for s, df in symbols.items():
            sub = df.loc[:f]
            if len(sub) < 25: continue
            mom[s] = sub["Close"].iloc[-1]/sub["Close"].iloc[-21] - 1
        if not mom: continue
        pick = max(mom, key=mom.get)
        df = symbols[pick]
        try:
            ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
        except KeyError:
            continue
        trades.append(Trade(pick, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                            "R11_credit_rot"))
    return trades

# ---------- R12 futures Donchian breakout (weekly, ATR stop) ----------
def r12_futures_donchian(univ=None):
    cls = "FUTURES"; univ = univ or ["CL=F","NG=F","GC=F","HG=F","SI=F"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        idx = df.index
        hh = df["High"].rolling(120).max().shift(1)
        ll = df["Low"].rolling(20).min().shift(1)
        a = atr(df)
        fridays = [d for d in idx if d.dayofweek == 4]
        for f in fridays[:-1]:
            i0 = idx.get_loc(f)
            if i0 < 130: continue
            c = df["Close"].iloc[i0]
            hh_v = hh.iloc[i0]; ll_v = ll.iloc[i0]
            a_v = a.iloc[i0]
            after = idx[idx > f]
            if len(after) < 6: continue
            mon_in = after[0]; i_in = idx.get_loc(mon_in)
            entry_px = df["Open"].iloc[i_in]
            if c > hh_v:
                side = "LONG"; stop = entry_px - 2*a_v
            elif c < ll_v:
                side = "SHORT"; stop = entry_px + 2*a_v
            else:
                continue
            # exit: close beyond stop or opposite 20d low/high, or 40-bar time stop
            exit_dt = None; exit_px = None
            for j in range(i_in, min(i_in+40, len(df))):
                cl_j = df["Close"].iloc[j]
                if side == "LONG" and cl_j <= stop:
                    exit_dt = idx[j]; exit_px = cl_j; break
                if side == "SHORT" and cl_j >= stop:
                    exit_dt = idx[j]; exit_px = cl_j; break
                if side == "LONG" and cl_j < ll.iloc[j]:
                    exit_dt = idx[j]; exit_px = cl_j; break
                if side == "SHORT" and cl_j > hh.iloc[j]:
                    exit_dt = idx[j]; exit_px = cl_j; break
            if exit_dt is None:
                j = min(i_in+40, len(df))-1
                exit_dt = idx[j]; exit_px = df["Close"].iloc[j]
            trades.append(Trade(sym, side, mon_in, exit_dt, entry_px, exit_px,
                                COST[cls], "R12_futures_donchian"))
    return trades

# ---------- R14 FX monthly cross-sectional momentum (long top-2) ----------
def r14_fx_monthly_momentum(univ=None, top=2, look=126):
    cls = "FOREX"; univ = univ or ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X",
                                   "USDCAD=X","NZDUSD=X","USDCHF=X","EURGBP=X"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["EURUSD=X"]
    # monthly signal: last trading day of each month
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 5: continue
            mom = sdf["Close"].iloc[-1]/sdf["Close"].iloc[-1-look] - 1
            scored.append((s, mom))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R14_fx_monthly_momentum"))
    return trades

# ---------- R15 bond yield-level duration switch (DGS10 vs 100d avg) ----------
def r15_bond_yield_switch():
    cls = "BOND"; trades = []
    tlt = get_series(cls, "TLT"); ief = get_series(cls, "IEF")
    if tlt is None or ief is None: return trades
    fred = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "data", "cache", "ooshunt", "DGS10_raw.csv"))
    fred["observation_date"] = pd.to_datetime(fred["observation_date"])
    fred = fred.set_index("observation_date").sort_index()
    dgs = fred["DGS10"].astype(float).ffill()
    dgs100 = dgs.rolling(100, min_periods=60).mean()
    # weekly Friday decision
    fridays = [d for d in tlt.index if d.dayofweek == 4]
    for f in fridays[:-1]:
        after = tlt.index[tlt.index > f]
        if len(after) < 6: continue
        mon_in = after[0]; mon_out = after[5]
        try:
            y_now = dgs.loc[:f].iloc[-1]
            y_avg = dgs100.loc[:f].iloc[-1]
        except Exception:
            continue
        if pd.isna(y_now) or pd.isna(y_avg):
            continue
        pick = "TLT" if y_now < y_avg else "IEF"
        df = tlt if pick == "TLT" else ief
        try:
            ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
        except KeyError:
            continue
        trades.append(Trade(pick, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                            "R15_bond_yield_switch"))
    return trades

# ---------- R16 futures Turtle 55d breakout (weekly, 20d exit) ----------
def r16_futures_turtle(univ=None, long_only=False):
    cls = "FUTURES"; univ = univ or ["CL=F","NG=F","GC=F","HG=F","SI=F","PL=F","PA=F"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        idx = df.index
        hh = df["High"].rolling(55).max().shift(1)
        ll = df["Low"].rolling(20).min().shift(1)
        fridays = [d for d in idx if d.dayofweek == 4]
        for f in fridays[:-1]:
            i0 = idx.get_loc(f)
            if i0 < 60: continue
            c = df["Close"].iloc[i0]
            hh_v = hh.iloc[i0]; ll_v = ll.iloc[i0]
            if pd.isna(hh_v) or pd.isna(ll_v): continue
            after = idx[idx > f]
            if len(after) < 6: continue
            mon_in = after[0]; i_in = idx.get_loc(mon_in)
            entry_px = df["Open"].iloc[i_in]
            side = "LONG" if c > hh_v else (None if long_only else ("SHORT" if c < ll_v else None))
            if side is None: continue
            exit_dt = None; exit_px = None
            for j in range(i_in, min(i_in+40, len(df))):
                cl_j = df["Close"].iloc[j]
                if side == "LONG" and cl_j < ll.iloc[j]:
                    exit_dt = idx[j]; exit_px = cl_j; break
                if side == "SHORT" and cl_j > hh.iloc[j]:
                    exit_dt = idx[j]; exit_px = cl_j; break
            if exit_dt is None:
                j = min(i_in+40, len(df))-1
                exit_dt = idx[j]; exit_px = df["Close"].iloc[j]
            trades.append(Trade(sym, side, mon_in, exit_dt, entry_px, exit_px,
                                COST[cls], "R16_futures_turtle"))
    return trades

# ---------- R17 commodity monthly momentum (long top-2) ----------
def r17_commodity_monthly_momentum(top=2, look=126):
    cls = "COMMODITY"; univ = ["GC=F","SI=F","CL=F","NG=F","HG=F","PL=F","PA=F","ZC=F","ZS=F"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["GC=F"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 5: continue
            mom = sdf["Close"].iloc[-1]/sdf["Close"].iloc[-1-look] - 1
            scored.append((s, mom))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R17_commodity_monthly_momentum"))
    return trades

# ---------- R18 crypto monthly risk-parity momentum ----------
def r18_crypto_monthly_rp_mom(univ=None, look=90):
    cls = "CRYPTO"; univ = univ or ["BTCUSDT","ETHUSDT","SOLUSDT","BNBUSDT"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["BTCUSDT"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scores = {}
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 30: continue
            c = sdf["Close"]
            mom = c.iloc[-1]/c.iloc[-1-look] - 1
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scores[s] = mom/vol
        if not scores: continue
        for s, sc in scores.items():
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R18_crypto_monthly_rp_mom"))
    return trades


# ---------- R19 equity seasonal+trend composite (SPY/QQQ) ----------
def r19_equity_seasonal_trend():
    trades = []
    for sym in ["SPY","QQQ"]:
        df = get_series("EQUITY", sym)
        if df is None: continue
        c = df["Close"]
        s200 = sma(c, 200)
        mon = df.index.month
        season = mon.isin([11,12,1,2,3,4])
        trend = c > s200
        pos = (season | trend).astype(float)
        trades += _trades_from_position(df, sym, "EQUITY", pos, "R19_equity_seasonal_trend")
    return trades

# ---------- R20 futures monthly momentum (long top-2) ----------
def r20_futures_monthly_momentum(top=2, look=126):
    cls = "FUTURES"; univ = ["CL=F","NG=F","GC=F","SI=F","HG=F","PL=F","PA=F","ES=F","NQ=F"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["GC=F"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 5: continue
            mom = sdf["Close"].iloc[-1]/sdf["Close"].iloc[-1-look] - 1
            scored.append((s, mom))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R20_futures_monthly_momentum"))
    return trades

# ---------- R21 commodity vol-scaled monthly momentum (long top-2) ----------
def r21_commodity_vol_mom(top=2, look=126):
    cls = "COMMODITY"; univ = ["GC=F","SI=F","CL=F","NG=F","HG=F","PL=F","PA=F","ZC=F","ZS=F"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["GC=F"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 30: continue
            c = sdf["Close"]
            mom = c.iloc[-1]/c.iloc[-1-look] - 1
            vol = c.iloc[-31:-1].std()
            if mom > 0 and vol > 0:
                scored.append((s, mom/vol))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R21_commodity_vol_mom"))
    return trades

# ---------- R22 bond monthly yield switch with cash filter ----------
def r22_bond_yield_monthly():
    cls = "BOND"; trades = []
    tlt = get_series(cls, "TLT")
    if tlt is None: return trades
    fred = pd.read_csv(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "data", "cache", "ooshunt", "DGS10_raw.csv"))
    fred["observation_date"] = pd.to_datetime(fred["observation_date"])
    fred = fred.set_index("observation_date").sort_index()
    dgs = fred["DGS10"].astype(float).ffill()
    dgs100 = dgs.rolling(100, min_periods=60).mean()
    months = sorted(set((d.year, d.month) for d in tlt.index))
    for (y, m) in months:
        sub = tlt.index[(tlt.index.year == y) & (tlt.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = tlt.index[tlt.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        try:
            y_now = dgs.loc[:f].iloc[-1]
            y_avg = dgs100.loc[:f].iloc[-1]
        except Exception:
            continue
        if pd.isna(y_now) or pd.isna(y_avg):
            continue
        sub_tlt = tlt.loc[:f]
        if len(sub_tlt) < 63: continue
        mom63 = sub_tlt["Close"].iloc[-1]/sub_tlt["Close"].iloc[-63] - 1
        if y_now < y_avg and mom63 > 0:
            try:
                ep = tlt.loc[mon_in, "Open"]; xp = tlt.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade("TLT", "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R22_bond_yield_monthly"))
    return trades


# ---------- R23 FX dual momentum (12m AND 3m positive, monthly long top-2) ----------
def r23_fx_dual_momentum(top=2):
    cls = "FOREX"; univ = ["EURUSD=X","GBPUSD=X","USDJPY=X","AUDUSD=X",
                           "USDCAD=X","NZDUSD=X","USDCHF=X","EURGBP=X"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["EURUSD=X"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < 130: continue
            c = sdf["Close"]
            mom12 = c.iloc[-1]/c.iloc[-127] - 1
            mom3 = c.iloc[-1]/c.iloc[-64] - 1
            if mom12 > 0 and mom3 > 0:
                scored.append((s, mom12))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R23_fx_dual_momentum"))
    return trades

# ---------- R24 futures 3m momentum (monthly long top-2) ----------
def r24_futures_3m_momentum(top=2, look=63):
    cls = "FUTURES"; univ = ["CL=F","NG=F","GC=F","SI=F","HG=F","PL=F","PA=F","ES=F","NQ=F"]
    data = {s: get_series(cls, s) for s in univ if get_series(cls, s) is not None}
    trades = []
    base = data["GC=F"]
    months = sorted(set((d.year, d.month) for d in base.index))
    for (y, m) in months:
        sub = base.index[(base.index.year == y) & (base.index.month == m)]
        if len(sub) < 5: continue
        f = sub[-1]
        after = base.index[base.index > f]
        if len(after) < 22: continue
        mon_in = after[0]; mon_out = after[21]
        scored = []
        for s, df in data.items():
            sdf = df.loc[:f]
            if len(sdf) < look + 5: continue
            mom = sdf["Close"].iloc[-1]/sdf["Close"].iloc[-1-look] - 1
            scored.append((s, mom))
        scored.sort(key=lambda x: x[1], reverse=True)
        picks = [s for s, _ in scored[:top]]
        for s in picks:
            df = data[s]
            try:
                ep = df.loc[mon_in, "Open"]; xp = df.loc[mon_out, "Open"]
            except KeyError:
                continue
            trades.append(Trade(s, "LONG", mon_in, mon_out, ep, xp, COST[cls],
                                "R24_futures_3m_momentum"))
    return trades

def r13_meme_rev(univ=None):
    cls = "MEMECOIN"; univ = univ or ["DOGEUSDT","SHIBUSDT","PEPEUSDT"]
    trades = []
    for sym in univ:
        df = get_series(cls, sym)
        if df is None: continue
        c = df["Close"]
        r = rsi(c)
        s50 = sma(c, 50)
        sig = (r < 25) & (c < s50)
        sig_idx = df.index[sig.fillna(False)]
        for t0 in sig_idx:
            i0 = df.index.get_loc(t0)
            if i0 + 1 >= len(df): continue
            entry_dt = df.index[i0+1]; entry_px = df["Open"].iloc[i0+1]
            exit_px = None; exit_dt = None
            for j in range(i0+1, min(i0+1+5, len(df))):
                cl_j = df["Close"].iloc[j]
                if cl_j <= entry_px*0.95:
                    exit_px = cl_j; exit_dt = df.index[j]; break
                if cl_j >= entry_px*1.08:
                    exit_px = cl_j; exit_dt = df.index[j]; break
            if exit_px is None:
                j = min(i0+1+5, len(df))-1
                exit_px = df["Close"].iloc[j]; exit_dt = df.index[j]
            trades.append(Trade(sym, "LONG", entry_dt, exit_dt, entry_px, exit_px,
                                COST[cls], "R13_meme_rev"))
    return trades
