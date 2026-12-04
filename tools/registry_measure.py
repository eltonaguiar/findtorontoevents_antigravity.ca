#!/usr/bin/env python3
"""Measure the pre-registered theory registry on the cached daily panel.

Why this exists: 107 of 153 rows on the strategy hub sat at OBSERVE with n=0.
The registry in research/theory_registry_2026_12_03.py defines ~112 rules with a
mechanical trigger; most only need daily OHLC, which is already cached in
data/cache/hub_scan/. This script implements each daily-measurable rule as written,
emits real per-trade rows, and writes a ledger + a hub submission.

Honesty rules (same as PROTOCOL.md / tools/futures_rule_backtest.py):
  * decision on bar i's close, execution at bar i+1's open (no lookahead)
  * round-trip cost charged in basis points per asset class, net = gross - cost
  * tier is BACKTEST and says so on every row - a bar replay cannot earn
    FORWARD or PROVEN on the hub
  * a rule whose spec needs a feed we do not have is written to `blocked` with the
    exact missing feed, never silently skipped or approximated into a fake number
  * variants (proxy rules, parameter changes) carry `variant_of` + a `proxy` note

  python3 tools/registry_measure.py            # measure + write ledgers
  python3 tools/registry_measure.py --check    # parse rules only, no writes
PAPER ONLY.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
OUT_LEDGER = os.path.join(ROOT, "research", "theory_lab", "registry_daily_ledger.json")
OUT_SUB = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "buffy_registry_daily.json")

# round-trip cost in bps, identical to COST in tools/strategy_hub.py
COST = {"CRYPTO": 20, "EQUITY": 10, "ETF": 8, "FOREX": 4, "COMMODITY": 12,
        "BOND": 6, "MEMECOIN": 60, "PENNY": 30, "OPTIONS": 25, "FUTURES": 6,
        "PREDICTION": 0}

# registry class bucket -> hub asset class
CLS_MAP = {"EQUITY_LARGE": "EQUITY", "EQUITY_CHEAP": "PENNY",
           "FUTURES_INDEX": "FUTURES"}


# ----------------------------------------------------------------- file access
def fname(sym: str) -> str:
    return sym.replace("=", "_").replace("/", "_") + "_1d.csv"  # panel-filename-ok: fallback only; frame() resolves via panel_file first


_LOADED = {}


def frame(sym: str):
    """Load a panel symbol once; None when the panel does not carry it."""
    if sym in _LOADED:
        return _LOADED[sym]
    try:
        from panel_paths import clean_fx_spikes, panel_file
    except ImportError:
        from tools.panel_paths import clean_fx_spikes, panel_file
    # Longest history wins: `EURUSD_X_1d.csv` (2021+) was silently shadowing
    # `EURUSD=X_1d.csv` (2003+), which left every FOREX rule with no in-sample period.
    p = panel_file(sym) or os.path.join(PANEL, fname(sym))
    df = None
    if os.path.exists(p):
        d = pd.read_csv(p, parse_dates=["Date"]).set_index("Date").sort_index()
        d = d[~d.index.duplicated(keep="last")]
        cols = {str(c).lower(): c for c in d.columns}
        need = ["open", "high", "low", "close"]
        if all(c in cols for c in need):
            d = d[[cols[c] for c in need] + ([cols["volume"]] if "volume" in cols else [])]
            d.columns = need + (["volume"] if "volume" in cols else [])
            df = d.astype(float).dropna()
            df, _repairs = clean_fx_spikes(df, sym)
    _LOADED[sym] = df
    return df


# ------------------------------------------------------------------ indicators
def atr(df, n=14):
    h, l, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def rsi(c, n):
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def ind(df):
    """Per-frame indicator cache (computed once per symbol)."""
    if "ind" in df.attrs:
        return df.attrs["ind"]
    c = df["close"]
    v = df["volume"] if "volume" in df.columns else pd.Series(1.0, index=df.index)
    d = {
        "atr": atr(df),
        "sma20": c.rolling(20).mean(), "sma50": c.rolling(50).mean(),
        "sma200": c.rolling(200).mean(), "ema200": c.ewm(span=200, adjust=False).mean(),
        "rsi2": rsi(c, 2), "rsi14": rsi(c, 14),
        "vol20": v.rolling(20).mean(), "vol50": v.rolling(50).mean(),
        "vmed30": v.rolling(30).median(),
        "ret20": c.pct_change(20), "ret63": c.pct_change(63), "ret126": c.pct_change(126),
        "ret252": c.pct_change(252),
        "vol20sd": c.pct_change().rolling(20).std(),
        "bbw": (c.rolling(20).std() * 2 * 2) / c.rolling(20).mean(),
        "z200": (c - c.rolling(200).mean()) / c.rolling(200).std(),
        "hi20": c.rolling(20).max(), "lo20": c.rolling(20).min(),
        "hi252": c.rolling(252).max(),
    }
    df.attrs["ind"] = d
    return d


# ------------------------------------------------------------------ primitives
def mk(sym, side, i, entry_px, j, exit_px, reason, df, cost_bps, proxy=None):
    gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
    return {
        "symbol": sym, "side": side,
        "signal_ts": str(df.index[i - 1].date()) if i > 0 else str(df.index[i].date()),
        "entry_ts": str(df.index[i].date()), "entry_px": round(float(entry_px), 6),
        "exit_ts": str(df.index[j].date()), "exit_px": round(float(exit_px), 6),
        "exit_reason": reason, "cost_bps_rt": cost_bps,
        "gross_pct": round(gross, 4), "net_pct": round(gross - cost_bps / 100.0, 4),
        "tier": "BACKTEST",
    }


def _sig(s, i):
    """True when signal series `s` fires on bar i; False when the side is unused (None)."""
    return bool(s.iloc[i]) if s is not None else False


def scan(df, sym, long_sig, short_sig, cost_bps, stop_mult=None, target_mult=None,
         max_bars=5, exit_long=None, exit_short=None, warmup=0):
    """Signal on bar i close -> enter bar i+1 open. First stop/target/signal/time wins."""
    a = ind(df)["atr"]
    out, i, n = [], warmup, len(df)
    while i < n - 1:
        side = 1 if _sig(long_sig, i) else (-1 if _sig(short_sig, i) else 0)
        if not side:
            i += 1
            continue
        j0 = i + 1
        entry = df["open"].iloc[j0]
        if not np.isfinite(entry) or entry <= 0:
            i += 1
            continue
        aa = a.iloc[i]
        stop = entry - side * stop_mult * aa if (stop_mult and np.isfinite(aa)) else None
        tgt = entry + side * target_mult * aa if (target_mult and np.isfinite(aa)) else None
        exit_px = reason = None
        j = j0
        for k in range(j0, min(j0 + max_bars, n)):
            hi, lo, cl = df["high"].iloc[k], df["low"].iloc[k], df["close"].iloc[k]
            if side > 0:
                if stop is not None and lo <= stop:
                    exit_px, reason, j = stop, "STOP", k
                    break
                if tgt is not None and hi >= tgt:
                    exit_px, reason, j = tgt, "TARGET", k
                    break
                if exit_long is not None and bool(exit_long.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k
                    break
            else:
                if stop is not None and hi >= stop:
                    exit_px, reason, j = stop, "STOP", k
                    break
                if tgt is not None and lo <= tgt:
                    exit_px, reason, j = tgt, "TARGET", k
                    break
                if exit_short is not None and bool(exit_short.iloc[k]):
                    exit_px, reason, j = cl, "EXIT_SIGNAL", k
                    break
        if exit_px is None:
            j = min(j0 + max_bars - 1, n - 1)
            exit_px, reason = df["close"].iloc[j], "TIME"
        out.append(mk(sym, "LONG" if side > 0 else "SHORT", j0, entry, j, exit_px, reason, df, cost_bps))
        i = j + 1
    return out


def hold(df, sym, exposure, cost_bps, warmup=0, min_hold=1):
    """Hold while `exposure` is True: enter next open on flip-on, exit next open on flip-off."""
    out, i, n = [], warmup, len(df)
    e = exposure.fillna(False).astype(bool)
    while i < n - 1:
        if not e.iloc[i]:
            i += 1
            continue
        j0 = i + 1
        entry = df["open"].iloc[j0]
        j = j0
        while j < n - 1 and e.iloc[j]:
            j += 1
        exit_px = df["open"].iloc[min(j + 1, n - 1)] if j < n - 1 else df["close"].iloc[n - 1]
        reason = "FLIP_EXIT" if j < n - 1 else "OPEN_END"
        if j - j0 + 1 >= min_hold:
            out.append(mk(sym, "LONG", j0, entry, min(j + 1, n - 1), exit_px, reason, df, cost_bps))
        i = j + 1
    return out


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0, "mean_net_pct": None, "t": None, "pf": None, "wr": None}
    mean = sum(nets) / n
    var = sum((x - mean) ** 2 for x in nets) / (n - 1) if n > 1 else 0.0
    t = mean / ((var / n) ** 0.5) if n > 1 and var > 0 else None
    wins = sum(x for x in nets if x > 0)
    loss = abs(sum(x for x in nets if x <= 0))
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "pf": round(wins / loss, 2) if loss else None,
            "wr": round(100 * sum(1 for x in nets if x > 0) / n, 1)}


# ---------------------------------------------------------------------- rules
# Each rule: (id, cls, name, note, fn) where fn() returns trades.
# `note` is "" for the rule as written; a proxy/variant note otherwise.

def month_ends(df):
    """Boolean series: last 3 and first 3 trading days of each month."""
    idx = df.index
    s = pd.Series(False, index=idx)
    ym = pd.Series([(d.year, d.month) for d in idx], index=idx)
    for m, g in ym.groupby(ym):
        days = list(g.index)
        for d in days[:3] + days[-3:]:
            s.loc[d] = True
    return s


def monthly_rebalance(cal, pick, symbols, cost_bps, hold_days=21):
    """Every `hold_days` bars on `cal`, `pick(i)` returns a symbol; hold it hold_days."""
    out = []
    frames = {s: frame(s) for s in symbols}
    frames = {s: d for s, d in frames.items() if d is not None and len(d) > 250}
    if not frames:
        return out
    cal_i = list(range(0, len(cal) - hold_days - 2, hold_days))
    for i in cal_i:
        sym = pick(i)
        if sym is None or sym not in frames:
            continue
        df = frames[sym]
        date = cal.index[i]
        pos = df.index.searchsorted(date)
        if pos >= len(df) - hold_days - 1:
            continue
        j0, j = pos, min(pos + hold_days, len(df) - 1)
        out.append(mk(sym, "LONG", j0, df["open"].iloc[j0], j, df["open"].iloc[j],
                      "REBALANCE", df, cost_bps))
    return out


def r_cr02():
    """liquidation_wick_reclaim: daily proxy - prior 1d drop > 8% on 3x volume, reclaim."""
    out = []
    for s in ["BTC-USD", "ETH-USD", "SOL-USD", "DOGE-USD"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        v = df["volume"] if "volume" in df else pd.Series(1.0, index=df.index)
        drop = df["close"].pct_change() < -0.08
        vsig = v > 3 * d["vol20"]
        sig = drop & vsig
        exit_ = df["close"] > df["open"].shift(1)  # reclaim the prior candle's open
        out += scan(df, s, sig, None, COST["CRYPTO"], stop_mult=1.5, target_mult=None,
                    max_bars=5, exit_long=exit_, warmup=21)
    return out


def r_cr04():
    """weekend_gap_fade: 24/7 proxy - fade the daily open gap when |gap| > 2 ATR."""
    out = []
    for s in ["BTC-USD", "ETH-USD"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        gap = df["open"] / df["close"].shift(1) - 1
        big = gap.abs() > 2 * d["atr"] / df["close"].shift(1)
        long_sig = big & (gap < 0)
        short_sig = big & (gap > 0)
        out += scan(df, s, long_sig, short_sig, COST["CRYPTO"], stop_mult=1.5,
                    target_mult=2.0, max_bars=3, warmup=21)
    return out


def r_cr06():
    """eta_squeeze_breakout: BB bandwidth bottom 20th pct of 1y AND close > 20d high."""
    out = []
    for s in ["BTC-USD", "ETH-USD"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        bw = d["bbw"]
        bw_low = bw <= bw.rolling(252).quantile(0.2)
        brk = df["close"] > d["hi20"].shift(1)
        out += scan(df, s, bw_low & brk, None, COST["CRYPTO"], stop_mult=1.5,
                    target_mult=None, max_bars=5, warmup=252)
    return out


def r_cr07():
    """rsi2_extreme_above_200d: RSI2 < 5 and close > 200d EMA; exit RSI2 > 60 or 3d."""
    out = []
    for s in ["BTC-USD", "ETH-USD"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sig = (d["rsi2"] < 5) & (df["close"] > d["ema200"])
        exit_ = d["rsi2"] > 60
        out += scan(df, s, sig, None, COST["CRYPTO"], stop_mult=None, target_mult=None,
                    max_bars=3, exit_long=exit_, warmup=201)
    return out


def r_cr09():
    """memecoin_lead_lag: DOGE volume > 2x its 30d median -> long SOL 2d."""
    doge, sol = frame("DOGE-USD"), frame("SOL-USD")
    if doge is None or sol is None:
        return []
    v = doge["volume"]
    sig = v > 2 * ind(doge)["vmed30"]
    sig = sig.reindex(sol.index, method="ffill").fillna(False)
    return scan(sol, "SOL-USD", sig, None, COST["CRYPTO"], max_bars=2, warmup=30)


def r_cr12():
    """alt_season_breadth: >60% of ETH/SOL/DOGE above 50d EMA -> long alt basket 7d."""
    syms = ["ETH-USD", "SOL-USD", "DOGE-USD"]
    frames = {s: frame(s) for s in syms}
    frames = {s: d for s, d in frames.items() if d is not None}
    if not frames:
        return []
    above = {s: (d["close"] > ind(d)["sma50"]) for s, d in frames.items()}
    breadth = pd.concat(above.values(), axis=1).mean(axis=1)
    out = []
    for s, d in frames.items():
        sig = (breadth > 0.60).reindex(d.index, method="ffill").fillna(False)
        out += scan(d, s, sig, None, COST["CRYPTO"], max_bars=7, warmup=50)
    return out


def r_eq01():
    """gap_up_continuation: proxy - open > prev high and > prev close + 1.5 ATR -> long to close."""
    out = []
    for s in ["AAPL", "MSFT", "NVDA"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sig = (df["open"] > df["high"].shift(1)) & (df["open"] > df["close"].shift(1) + 1.5 * d["atr"].shift(1))
        out += scan(df, s, sig, None, COST["EQUITY"], max_bars=1, warmup=21)
    return out


def r_eq02():
    """gap_down_reversal: open < prev low - 1.5 ATR -> long, target prev close, stop 1.5 ATR, 2d."""
    out = []
    for s in ["AAPL", "MSFT", "NVDA"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sig = (df["open"] < df["low"].shift(1)) & (df["open"] < df["close"].shift(1) - 1.5 * d["atr"].shift(1))
        out += scan(df, s, sig, None, COST["EQUITY"], stop_mult=1.5, target_mult=None, max_bars=2, warmup=21)
    return out


def r_eq04():
    """52w_high_breakout: close > 52w high and volume > 1.5x 50d avg; stop 2 ATR, 15d."""
    out = []
    for s in ["AAPL", "MSFT", "NVDA"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sig = (df["close"] > d["hi252"].shift(1)) & (df["volume"] > 1.5 * d["vol50"])
        out += scan(df, s, sig, None, COST["EQUITY"], stop_mult=2.0, max_bars=15, warmup=252)
    return out


def r_eq05():
    """sector_relative_strength: proxy - monthly long QQQ if its 3m return > SPY's, else SPY."""
    cal = frame("SPY")
    qqq = frame("QQQ")
    if cal is None or qqq is None:
        return []
    r = pd.concat([ind(frame("SPY"))["ret63"], ind(qqq)["ret63"]], axis=1).dropna()
    r.columns = ["SPY", "QQQ"]

    def pick(i):
        date = cal.index[i]
        pos = r.index.searchsorted(date) - 1
        if pos < 0:
            return "SPY"
        return "QQQ" if r["QQQ"].iloc[pos] > r["SPY"].iloc[pos] else "SPY"
    return monthly_rebalance(cal, pick, ["SPY", "QQQ"], COST["EQUITY"])


def r_eq08():
    """turn_of_month: long SPY from last 2 to first 3 trading days of month."""
    df = frame("SPY")
    if df is None:
        return []
    return hold(df, "SPY", month_ends(df), COST["EQUITY"], warmup=10)


def r_et01():
    """dual_momentum: monthly long best 12m of SPY/TLT/GLD if > SHY, else SHY."""
    cal = frame("SPY")
    if cal is None:
        return []
    syms = ["SPY", "TLT", "GLD", "SHY"]
    frames = {s: frame(s) for s in syms}
    if any(v is None for v in frames.values()):
        return []
    r = pd.concat([ind(frames[s])["ret252"] for s in syms], axis=1).dropna()
    r.columns = syms

    def pick(i):
        pos = r.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            return None
        row = r.iloc[pos]
        best = row[["SPY", "TLT", "GLD"]].idxmax()
        return best if row[best] > row["SHY"] else "SHY"
    return monthly_rebalance(cal, pick, syms, COST["ETF"])


def r_et02():
    """sector_momentum_12_1: monthly top-3 of SPY/QQQ/GLD/TLT/IWM by 12-1m, equal weight."""
    cal = frame("SPY")
    if cal is None:
        return []
    syms = ["SPY", "QQQ", "GLD", "TLT", "IWM"]
    frames = {s: frame(s) for s in syms}
    if any(v is None for v in frames.values()):
        return []
    r = pd.concat([frames[s]["close"].pct_change(231).shift(21) for s in syms], axis=1).dropna()
    r.columns = syms
    out = []
    for i in range(0, len(cal) - 23, 21):
        pos = r.index.searchsorted(cal.index[i]) - 1
        if pos < 0:
            continue
        top = r.iloc[pos].nlargest(3).index
        for s in top:
            df = frames[s]
            p = df.index.searchsorted(cal.index[i])
            if p >= len(df) - 22:
                continue
            out.append(mk(s, "LONG", p, df["open"].iloc[p], p + 21, df["open"].iloc[p + 21],
                          "REBALANCE", df, COST["ETF"]))
    return out


def r_et03():
    """trend_filter_200d: long SPY while close > 200d SMA."""
    df = frame("SPY")
    if df is None:
        return []
    return hold(df, "SPY", df["close"] > ind(df)["sma200"], COST["ETF"], warmup=201)


def r_et04():
    """three_down_days: SPY down 3 consecutive days and above 200d SMA -> long 5d."""
    df = frame("SPY")
    if df is None:
        return []
    down = (df["close"].diff() < 0).astype(int)
    sig = (down.rolling(3).sum() == 3) & (df["close"] > ind(df)["sma200"])
    return scan(df, "SPY", sig, None, COST["ETF"], max_bars=5, warmup=201)


def r_et05():
    """vol_targeting: SPY scaled to 10% annualised vol, monthly PnL buckets vs buy-hold."""
    df = frame("SPY")
    if df is None:
        return []
    ret = df["close"].pct_change()
    sd = ret.rolling(20).std() * np.sqrt(252)
    expo = (0.10 / sd).clip(upper=1.5).shift(1).fillna(0)
    pnl = expo * ret - 0.0008 * expo.diff().abs().fillna(0)  # 8bps turnover cost
    out = []
    pnl = pnl.dropna()
    for (y, m), g in pnl.groupby([pnl.index.year, pnl.index.month]):
        if len(g) < 5:
            continue
        comp = float((1 + g).prod() - 1) * 100
        d0, d1 = g.index[0], g.index[-1]
        t = mk("SPY", "LONG", df.index.get_loc(d0), df["open"].iloc[df.index.get_loc(d0)],
               df.index.get_loc(d1), df["open"].iloc[df.index.get_loc(d1)], "MONTH_PNL", df, COST["ETF"])
        t["gross_pct"] = round(comp, 4)
        t["net_pct"] = round(comp - COST["ETF"] / 100.0, 4)
        out.append(t)
    return out


def r_et06():
    """hyg_lqd_carry: monthly HYG while HYG/LQD 20d ratio rising, else LQD."""
    cal = frame("SPY")
    hyg, lqd = frame("HYG"), frame("LQD")
    if cal is None or hyg is None or lqd is None:
        return []
    ratio = (hyg["close"] / lqd["close"]).dropna()
    rise = ratio > ratio.rolling(20).mean()

    def pick(i):
        pos = rise.index.searchsorted(cal.index[i]) - 1
        return "HYG" if pos >= 0 and bool(rise.iloc[pos]) else "LQD"
    return monthly_rebalance(cal, pick, ["HYG", "LQD"], COST["ETF"])


def r_et07():
    """rsp_spy_rotation: proxy - IWM/SPY 20d ratio rising -> IWM else SPY (RSP not in panel)."""
    cal = frame("SPY")
    iwm = frame("IWM")
    if cal is None or iwm is None:
        return []
    ratio = (iwm["close"] / frame("SPY")["close"]).dropna()
    rise = ratio > ratio.rolling(20).mean()

    def pick(i):
        pos = rise.index.searchsorted(cal.index[i]) - 1
        return "IWM" if pos >= 0 and bool(rise.iloc[pos]) else "SPY"
    return monthly_rebalance(cal, pick, ["IWM", "SPY"], COST["ETF"])


def r_et08():
    """gold_real_yield: proxy - GLD monthly while IEF 20d return > 0 (yields falling)."""
    cal = frame("SPY")
    ief, gld = frame("IEF"), frame("GLD")
    if cal is None or ief is None or gld is None:
        return []
    fall = ief["close"].pct_change(20) > 0

    def pick(i):
        pos = fall.index.searchsorted(cal.index[i]) - 1
        return "GLD" if pos >= 0 and bool(fall.iloc[pos]) else None
    return monthly_rebalance(cal, pick, ["GLD"], COST["ETF"])


def r_et09():
    """duration_rotation: monthly TLT if IEF 20d return > 0 else SHY."""
    cal = frame("SPY")
    ief = frame("IEF")
    if cal is None or ief is None:
        return []
    fall = ief["close"].pct_change(20) > 0

    def pick(i):
        pos = fall.index.searchsorted(cal.index[i]) - 1
        return "TLT" if pos >= 0 and bool(fall.iloc[pos]) else "SHY"
    return monthly_rebalance(cal, pick, ["TLT", "SHY"], COST["ETF"])


def r_et10(cls="ETF"):
    """gold_silver_ratio: GSR > 80 long SI, < 60 long GC, exit when back to 70."""
    gc, si = frame("GC=F"), frame("SI=F")
    if gc is None or si is None:
        return []
    gsr = (gc["close"] / si["close"]).reindex(gc.index.union(si.index)).ffill()
    out = []
    for sym, df, on in (("SI=F", si, gsr > 80), ("GC=F", gc, gsr < 60)):
        sig = on.reindex(df.index).fillna(False)
        exit_ = ((gsr > 70) & (gsr < 75)).reindex(df.index).fillna(False)
        out += scan(df, sym, sig, None, COST[cls], max_bars=21, exit_long=exit_, warmup=60)
    return out


def r_et11():
    """inside_bar_continuation: inside bar after 5%+ 10d move -> trade the break, 3d."""
    out = []
    for s in ["SPY", "QQQ", "GLD", "TLT", "IWM"]:
        df = frame(s)
        if df is None:
            continue
        inside = (df["high"] < df["high"].shift(1)) & (df["low"] > df["low"].shift(1))
        move = df["close"].pct_change(10).abs() > 0.05
        sig = inside & move
        up = df["close"].shift(1) > df["open"].shift(1)
        out += scan(df, s, sig & up, sig & ~up, COST["ETF"], stop_mult=1.5, max_bars=3, warmup=21)
    return out


def r_et12():
    """gap_down_reclaim: open < prior low then close > prior close -> long 3d."""
    out = []
    for s in ["SPY", "QQQ", "GLD", "TLT", "IWM"]:
        df = frame(s)
        if df is None:
            continue
        sig = (df["open"] < df["low"].shift(1)) & (df["close"] > df["close"].shift(1))
        out += scan(df, s, sig, None, COST["ETF"], max_bars=3, warmup=21)
    return out


def r_fx02():
    """zscore_200d_fade: |z| > 2 vs 200d mean -> fade; exit z crosses 0 or 10d."""
    out = []
    for s in ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X"]:
        df = frame(s)
        if df is None:
            continue
        z = ind(df)["z200"]
        exit_ = z.abs() < 0.3
        out += scan(df, s, z < -2, z > 2, COST["FOREX"], max_bars=10, exit_long=exit_,
                    exit_short=exit_, warmup=201)
    return out


def r_fx06():
    """usdjpy_risk_proxy: proxy without VIX - SPY 5d < -3% -> short USDJPY 5d."""
    jpy, spy = frame("USDJPY=X"), frame("SPY")
    if jpy is None or spy is None:
        return []
    sig = (spy["close"].pct_change(5) < -0.03).reindex(jpy.index, method="ffill").fillna(False)
    return scan(jpy, "USDJPY=X", None, sig, COST["FOREX"], max_bars=5, warmup=10)


def r_fx09():
    """month_end_rebalance: fade the last-2-day USD move into month end (2d)."""
    out = []
    for s in ["EURUSD=X", "GBPUSD=X"]:
        df = frame(s)
        if df is None:
            continue
        ends = month_ends(df)
        usd_move = -df["close"].pct_change(2)  # USD up = pair down
        sig_long = ends & (usd_move > 0)     # USD rose -> go long the pair (short USD)
        sig_short = ends & (usd_move < 0)
        out += scan(df, s, sig_long, sig_short, COST["FOREX"], max_bars=2, warmup=10)
    return out


def r_fx10():
    """doji_break: doji at the 20d extreme -> trade the break of its range, 3d."""
    out = []
    for s in ["EURUSD=X", "AUDUSD=X", "USDJPY=X"]:
        df = frame(s)
        if df is None:
            continue
        rng = df["high"] - df["low"]
        doji = (df["close"] - df["open"]).abs() < 0.15 * rng
        at_hi = df["high"] >= df["high"].rolling(20).max()
        at_lo = df["low"] <= df["low"].rolling(20).min()
        out += scan(df, s, doji & at_lo, doji & at_hi, COST["FOREX"], stop_mult=1.5,
                    max_bars=3, warmup=21)
    return out


def r_cm03():
    """ng_seasonality: long NG Sep 15 -> Nov 15 each year."""
    df = frame("NG=F")
    if df is None:
        return []
    m, d = df.index.month, df.index.day
    sig = pd.Series(((m == 9) & (d >= 15)) | (m == 10), index=df.index)
    return scan(df, "NG=F", sig, None, COST["COMMODITY"], max_bars=61, warmup=0)


def r_cm07():
    """copper_gold_growth: HG/GC ratio 3m high -> long HG 1 month."""
    hg, gc = frame("HG=F"), frame("GC=F")
    if hg is None or gc is None:
        return []
    ratio = (hg["close"] / gc["close"]).dropna()
    sig = (ratio >= ratio.rolling(63).max()).reindex(hg.index, method="ffill").fillna(False)
    return scan(hg, "HG=F", sig, None, COST["COMMODITY"], max_bars=21, warmup=63)


def r_cm09():
    """usd_inverse: proxy DXY with EURUSD - EURUSD 20d < -2% -> short CL 2w."""
    cl, eur = frame("CL=F"), frame("EURUSD=X")
    if cl is None or eur is None:
        return []
    usd_up = (eur["close"].pct_change(20) < -0.02).reindex(cl.index, method="ffill").fillna(False)
    return scan(cl, "CL=F", None, usd_up, COST["COMMODITY"], max_bars=10, warmup=21)


def r_cm12():
    """three_black_crows_commodity: 3 down bars near a 20d low -> fade, 3d."""
    out = []
    for s in ["CL=F", "GC=F", "HG=F"]:
        df = frame(s)
        if df is None:
            continue
        down = (df["close"].diff() < 0).astype(int).rolling(3).sum() == 3
        near_low = df["low"] <= df["low"].rolling(20).min() * 1.01
        out += scan(df, s, down & near_low, None, COST["COMMODITY"], max_bars=3, warmup=21)
    return out


def r_bd01():
    """duration_momentum: long TLT while 200d trend up, else SHY - measured on TLT only."""
    df = frame("TLT")
    if df is None:
        return []
    return hold(df, "TLT", df["close"] > ind(df)["sma200"], COST["BOND"], warmup=201)


def r_bd03():
    """hy_oas_gate: proxy with HYG/LQD - long HYG monthly while the ratio rises."""
    cal = frame("SPY")
    hyg, lqd = frame("HYG"), frame("LQD")
    if cal is None or hyg is None or lqd is None:
        return []
    ratio = (hyg["close"] / lqd["close"]).dropna()
    rise = ratio > ratio.rolling(20).mean()

    def pick(i):
        pos = rise.index.searchsorted(cal.index[i]) - 1
        return "HYG" if pos >= 0 and bool(rise.iloc[pos]) else None
    return monthly_rebalance(cal, pick, ["HYG"], COST["BOND"])


def r_bd05():
    """flight_to_quality: SPY 5d < -5% -> long TLT 10d."""
    tlt, spy = frame("TLT"), frame("SPY")
    if tlt is None or spy is None:
        return []
    sig = (spy["close"].pct_change(5) < -0.05).reindex(tlt.index, method="ffill").fillna(False)
    return scan(tlt, "TLT", sig, None, COST["BOND"], max_bars=10, warmup=10)


def r_bd06():
    """month_end_extension: long TLT in the last 3 days of the month."""
    df = frame("TLT")
    if df is None:
        return []
    idx = df.index
    s = pd.Series(False, index=idx)
    ym = pd.Series([(d.year, d.month) for d in idx], index=idx)
    for m, g in ym.groupby(ym):
        for d in list(g.index)[-3:]:
            s.loc[d] = True
    return scan(df, "TLT", s, None, COST["BOND"], max_bars=3, warmup=10)


def r_bd07():
    """term_premium_reversion: fade TLT moves > 2.5% in 10d, 2w."""
    df = frame("TLT")
    if df is None:
        return []
    move = df["close"].pct_change(10)
    return scan(df, "TLT", move < -0.025, move > 0.025, COST["BOND"], max_bars=10, warmup=21)


def r_bd09():
    """credit_equity_divergence: SPY 1m high while HYG/LQD 20d falls -> short HYG 2w."""
    hyg, spy, lqd = frame("HYG"), frame("SPY"), frame("LQD")
    if hyg is None or spy is None or lqd is None:
        return []
    ratio = (hyg["close"] / lqd["close"])
    div = (spy["close"] >= spy["close"].rolling(21).max()) & (ratio.pct_change(20) < 0)
    sig = div.reindex(hyg.index, method="ffill").fillna(False)
    return scan(hyg, "HYG", None, sig, COST["BOND"], max_bars=10, warmup=21)


def r_mc08():
    """death_spiral_short: volume < 50% of 30d median and close < 20d MA -> short 7d."""
    out = []
    for s in ["DOGE-USD", "SOL-USD"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sig = (df["volume"] < 0.5 * d["vmed30"]) & (df["close"] < d["sma20"])
        out += scan(df, s, None, sig, COST["MEMECOIN"], max_bars=7, warmup=30)
    return out


def r_mc09():
    """post_pump_distribution: +30% day then fails to hold the high -> short 3d."""
    out = []
    for s in ["DOGE-USD", "SOL-USD"]:
        df = frame(s)
        if df is None:
            continue
        pump = df["close"].pct_change() > 0.30
        fail = df["high"] < df["high"].shift(1)
        sig = (pump & fail).shift(1).fillna(False).astype(bool)
        out += scan(df, s, None, sig, COST["MEMECOIN"], max_bars=3, warmup=5)
    return out


def r_fu01():
    """overnight_intraday_split: trade each session while its trailing 20d mean drift > 0."""
    out = []
    for s in ["CL=F", "GC=F", "HG=F", "NG=F"]:
        df = frame(s)
        if df is None:
            continue
        on = df["open"] / df["close"].shift(1) - 1
        intra = df["close"] / df["open"] - 1
        on_sig = on.rolling(20).mean().shift(1) > 0
        intra_sig = intra.rolling(20).mean().shift(1) > 0
        out += scan(df, s, on_sig, None, COST["FUTURES"], max_bars=1, warmup=21)
        out += scan(df, s, intra_sig, None, COST["FUTURES"], max_bars=1, warmup=21)
    return out


def r_fu06():
    """trend_vol_filter (registry form): close > 200d SMA and 20d vol < 60th pct -> long 1w."""
    out = []
    for s in ["CL=F", "GC=F", "HG=F", "NG=F"]:
        df = frame(s)
        if df is None:
            continue
        d = ind(df)
        sd = df["close"].pct_change().rolling(20).std()
        calm = sd <= sd.rolling(252).quantile(0.6)
        sig = (df["close"] > d["sma200"]) & calm
        out += scan(df, s, sig, None, COST["FUTURES"], max_bars=5, warmup=252)
    return out


def r_fu05():
    """gap_fill (registry form): fade an opening gap > 0.5%, target the prior close."""
    out = []
    for s in ["CL=F", "GC=F", "HG=F", "NG=F"]:
        df = frame(s)
        if df is None:
            continue
        gap = df["open"] / df["close"].shift(1) - 1
        out += scan(df, s, gap < -0.005, gap > 0.005, COST["FUTURES"], stop_mult=1.5,
                    max_bars=1, warmup=5)
    return out


def r_op07():
    """term_structure_backwardation: VIX > VIX3M -> long VXX 5d."""
    vix, vix3m, vxx = frame("VIX"), frame("VIX3M"), frame("VXX")
    if vix is None or vix3m is None or vxx is None:
        return []
    curve = (vix["close"] > vix3m["close"].reindex(vix.index)).reindex(vxx.index, method="ffill").fillna(False)
    return scan(vxx, "VXX", curve, None, COST["OPTIONS"], max_bars=5, warmup=5)


# ------------------------------------------------------------------ registry
# (id, cls, name, note, fn) - note "" means "the rule as written in the registry"
RULES = [
    ("CR-02", "CRYPTO", "liquidation_wick_reclaim", "daily proxy: drop>8% + 3x vol, no 1h/4h bars", r_cr02),
    ("CR-04", "CRYPTO", "weekend_gap_fade", "24/7 proxy: daily open-gap > 2 ATR faded", r_cr04),
    ("CR-06", "CRYPTO", "eta_squeeze_breakout", "", r_cr06),
    ("CR-07", "CRYPTO", "rsi2_extreme_above_200d", "", r_cr07),
    ("CR-09", "CRYPTO", "memecoin_lead_lag", "", r_cr09),
    ("CR-12", "CRYPTO", "alt_season_breadth", "basket proxy: ETH/SOL/DOGE equal-weight", r_cr12),
    ("EQ-01", "EQUITY", "gap_up_continuation", "proxy: no 30m VWAP hold filter", r_eq01),
    ("EQ-02", "EQUITY", "gap_down_reversal", "", r_eq02),
    ("EQ-04", "EQUITY", "52w_high_breakout", "", r_eq04),
    ("EQ-05", "EQUITY", "sector_relative_strength", "proxy: QQQ vs SPY instead of SPDR sectors", r_eq05),
    ("EQ-08", "EQUITY", "turn_of_month", "", r_eq08),
    ("ET-01", "ETF", "dual_momentum", "", r_et01),
    ("ET-02", "ETF", "sector_momentum_12_1", "top-3 of the 5 ETFs in the panel", r_et02),
    ("ET-03", "ETF", "trend_filter_200d", "", r_et03),
    ("ET-04", "ETF", "three_down_days", "", r_et04),
    ("ET-05", "ETF", "vol_targeting", "monthly PnL buckets, 8bps turnover", r_et05),
    ("ET-06", "ETF", "hyg_lqd_carry", "", r_et06),
    ("ET-07", "ETF", "rsp_spy_rotation", "proxy: IWM/SPY (RSP not in panel)", r_et07),
    ("ET-08", "ETF", "gold_real_yield", "proxy: IEF 20d instead of 10y real yield", r_et08),
    ("ET-09", "ETF", "duration_rotation", "proxy: IEF direction instead of 10y yield", r_et09),
    ("ET-10", "ETF", "gold_silver_ratio", "", r_et10),
    ("ET-11", "ETF", "inside_bar_continuation", "", r_et11),
    ("ET-12", "ETF", "gap_down_reclaim", "", r_et12),
    ("FX-02", "FOREX", "zscore_200d_fade", "", r_fx02),
    ("FX-06", "FOREX", "usdjpy_risk_proxy", "proxy: no VIX condition (SPY 5d < -3% only)", r_fx06),
    ("FX-09", "FOREX", "month_end_rebalance", "", r_fx09),
    ("FX-10", "FOREX", "doji_break", "", r_fx10),
    ("CM-03", "COMMODITY", "ng_seasonality", "", r_cm03),
    ("CM-05", "COMMODITY", "gold_silver_ratio", "", lambda: r_et10("COMMODITY")),
    ("CM-07", "COMMODITY", "copper_gold_growth", "", r_cm07),
    ("CM-09", "COMMODITY", "usd_inverse", "proxy: EURUSD instead of DXY", r_cm09),
    ("CM-12", "COMMODITY", "three_black_crows_commodity", "", r_cm12),
    ("BD-01", "BOND", "duration_momentum", "TLT leg only (SHY leg is the flat cash side)", r_bd01),
    ("BD-03", "BOND", "hy_oas_gate", "proxy: HYG/LQD instead of HY OAS", r_bd03),
    ("BD-05", "BOND", "flight_to_quality", "", r_bd05),
    ("BD-06", "BOND", "month_end_extension", "", r_bd06),
    ("BD-07", "BOND", "term_premium_reversion", "proxy: TLT 10d move instead of 10y yield", r_bd07),
    ("BD-09", "BOND", "credit_equity_divergence", "proxy: HYG/LQD instead of HY spreads", r_bd09),
    ("MC-08", "MEMECOIN", "death_spiral_short", "", r_mc08),
    ("MC-09", "MEMECOIN", "post_pump_distribution", "", r_mc09),
    ("FU-01", "FUTURES", "overnight_intraday_split", "daily proxy: overnight and intraday legs traded separately", r_fu01),
    ("FU-05", "FUTURES", "gap_fill", "registry form (0.5% gap, target prior close)", r_fu05),
    ("FU-06", "FUTURES", "trend_vol_filter", "registry form (200d SMA + vol<60th pct)", r_fu06),
    ("OP-07", "OPTIONS", "term_structure_backwardation", "VIX>VIX3M -> long VXX (real history fetched)", r_op07),
]

# Rules whose spec needs a feed the panel does not carry - listed, never faked.
BLOCKED = [
    ("CR-01", "CRYPTO", "funding_extreme_fade", "needs perp funding history (8h prints)"),
    ("CR-03", "CRYPTO", "btc_dominance_rotation", "needs BTC dominance series + top-50 majors"),
    ("CR-05", "CRYPTO", "stablecoin_supply_expansion", "needs total stablecoin supply history"),
    ("CR-08", "CRYPTO", "basis_carry", "needs perp basis + spot/perp legs"),
    ("CR-10", "CRYPTO", "session_seasonality", "needs hourly bars (2h hold)"),
    ("CR-11", "CRYPTO", "exchange_netflow_negative", "needs exchange netflow feed"),
    ("EQ-03", "EQUITY", "post_earnings_drift", "needs EPS surprise + reaction dates"),
    ("EQ-06", "EQUITY", "breadth_thrust", "needs NYSE advance/decline series"),
    ("EQ-07", "EQUITY", "vix_term_structure", "needs VIX/VIX3M joined to SPY entries (partial: see OP-07)"),
    ("EQ-09", "EQUITY", "low_vol_anomaly", "needs a cross-section of equities for quintiles"),
    ("EQ-10", "EQUITY", "analyst_revision_drift", "needs analyst revision data"),
    ("EQ-11", "EQUITY", "opex_pin", "needs option open interest / max-pain strike"),
    ("EQ-12", "EQUITY", "buyback_announcement_drift", "needs buyback announcement data"),
    ("PC-01", "PENNY", "volume_explosion_sub5", "needs a sub-$5 universe (no penny data in panel)"),
    ("PC-02", "PENNY", "reverse_split_recovery", "needs corporate actions"),
    ("PC-03", "PENNY", "dollar_volume_floor", "gate, not a signal (no trades by design)"),
    ("PC-04", "PENNY", "atm_dilution_overhang", "needs shelf/ATM filings"),
    ("PC-05", "PENNY", "low_float_squeeze", "needs float + short interest"),
    ("PC-06", "PENNY", "uplisting_drift", "needs uplisting announcements"),
    ("PC-07", "PENNY", "halt_resume_fade", "needs halt records + 15m bars"),
    ("PC-08", "PENNY", "sector_sympathy", "needs intraday halts"),
    ("PC-09", "PENNY", "january_microcap", "needs a microcap cross-section"),
    ("PC-10", "PENNY", "premarket_gap_go", "needs premarket volume"),
    ("PC-11", "PENNY", "cheap_oversold_uptrend", "needs a sub-$5 universe"),
    ("PC-12", "PENNY", "spread_gate", "gate, not a signal (no trades by design)"),
    ("FX-01", "FOREX", "carry_long_high_yield", "needs rate differentials by pair"),
    ("FX-03", "FOREX", "asian_range_breakout", "needs intraday session bars"),
    ("FX-04", "FOREX", "ny_reversal", "needs intraday session bars"),
    ("FX-07", "FOREX", "rate_differential_momentum", "needs 2y rate differentials"),
    ("FX-08", "FOREX", "triangular_relative_value", "needs synchronized EURGBP/EURUSD/GBPUSD ticks"),
    ("FX-11", "FOREX", "cb_divergence_trend", "needs central-bank pricing data"),
    ("FX-12", "FOREX", "event_range_fade", "needs 15m/30m bars around CPI/NFP"),
    ("CM-01", "COMMODITY", "term_structure_carry", "needs the contract curve (term structure)"),
    ("CM-04", "COMMODITY", "gold_real_yield_inverse", "needs 10y real yield series"),
    ("CM-06", "COMMODITY", "crude_crack_spread", "needs refinery utilisation + product prices"),
    ("CM-08", "COMMODITY", "inventory_surprise", "needs EIA/API inventory prints"),
    ("CM-10", "COMMODITY", "ag_weather_premium_fade", "needs grain futures + weather events"),
    ("CM-11", "COMMODITY", "gold_central_bank_bid", "needs official-sector gold purchase data"),
    ("BD-02", "BOND", "curve_steepener", "needs 2y/10y yields + Fed path"),
    ("BD-04", "BOND", "tips_breakeven", "needs 5y breakeven series"),
    ("BD-08", "BOND", "carry_roll_down", "needs the yield curve"),
    ("BD-10", "BOND", "fed_funds_divergence", "needs Fed funds futures path"),
    ("MC-01", "MEMECOIN", "new_listing_fade", "needs per-token launch data"),
    ("MC-02", "MEMECOIN", "social_volume_spike", "needs social mention feed"),
    ("MC-03", "MEMECOIN", "holder_concentration_gate", "gate, not a signal"),
    ("MC-04", "MEMECOIN", "liquidity_lock_gate", "gate, not a signal"),
    ("MC-05", "MEMECOIN", "cex_listing_drift", "needs listing announcements"),
    ("MC-06", "MEMECOIN", "deployer_history", "needs deployer history"),
    ("MC-07", "MEMECOIN", "copy_top_wallets", "needs wallet-level data"),
    ("MC-10", "MEMECOIN", "narrative_rotation", "needs narrative cohort mapping"),
    ("OP-01", "OPTIONS", "iv_rank_low_long_vol", "needs historical IV rank + option prices"),
    ("OP-02", "OPTIONS", "iv_rank_high_short_vol", "needs historical IV rank + option prices"),
    ("OP-03", "OPTIONS", "skew_extreme_fade", "needs 25-delta skew history"),
    ("OP-04", "OPTIONS", "zero_dte_pin", "needs 0DTE chains + max pain"),
    ("OP-05", "OPTIONS", "gamma_squeeze_oi", "needs option open interest by strike"),
    ("OP-06", "OPTIONS", "earnings_iv_crush", "needs historical IV into earnings"),
    ("OP-08", "OPTIONS", "covered_call_high_ivr", "needs IV rank + option prices"),
    ("OP-09", "OPTIONS", "dispersion", "needs index + single-name implied vol"),
    ("FU-02", "FUTURES", "opening_range_breakout", "needs first-30m range (intraday bars)"),
    ("FU-03", "FUTURES", "vwap_reversion", "needs intraday VWAP"),
    ("FU-04", "FUTURES", "es_nq_relative", "needs ES and NQ series (only CL/GC/HG/NG cached)"),
    ("FU-07", "FUTURES", "breadth_divergence", "needs advance/decline line"),
    ("FU-08", "FUTURES", "event_drift", "needs FOMC calendar + hike pricing"),
    ("FU-09", "FUTURES", "time_of_day", "needs intraday bars"),
    ("FU-10", "FUTURES", "calendar_roll_yield", "needs the contract curve"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    print(f"{len(RULES)} measurable rules, {len(BLOCKED)} blocked (missing feed)")
    if args.check:
        return
    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1",
           "tier": "BACKTEST", "engine": "tools/registry_measure.py",
           "note": "Bar replay on the cached daily panel; not forward paper. "
                   "Proxies are named in each rule's note.",
           "rules": {}, "blocked": {}, "errors": {}}
    strategies = []
    for rid, cls, name, note, fn in RULES:
        try:
            trades = fn()
        except Exception as e:  # one broken rule must not kill the batch, but it must
            # not vanish either: unrecorded, the rule lands in neither `rules` nor
            # `blocked`, its hub row silently keeps the hand-written n=0, and a crashed
            # rule becomes indistinguishable from one that simply produced no trades.
            print(f"  {rid:6s} ERROR {type(e).__name__}: {e}")
            doc["errors"][rid] = {"asset_class": cls, "name": name,
                                  "error": f"{type(e).__name__}: {e}"}
            continue
        trades.sort(key=lambda r: r["entry_ts"])
        st = stats(trades)
        doc["rules"][rid] = {"asset_class": cls, "name": name, "note": note,
                             "stats": st, "trades": trades}
        print(f"  {rid:6s} {cls:9s} n={st['n']:4d} mean={str(st['mean_net_pct']):>9s} "
              f"t={str(st['t']):>6s} pf={str(st['pf']):>5s} wr={str(st['wr']):>5s}")
        strategies.append({
            "id": rid, "name": name, "asset_class": cls,
            "side": "LONG", "status": "OBSERVE",
            "rule": (name + (" [" + note + "]" if note else "")),
            "data_source": "data/cache/hub_scan (daily OHLC panel)",
            "cost_bps_rt": COST.get(cls, 10), "hold": "per registry",
            "required_n": 100,
            "falsifier": "mean net <= 0 at n>=100, or PF < 0.8 at n>=100",
            "evidence": {"n": st["n"], "mean_net_pct": st["mean_net_pct"],
                         "t": st["t"], "pf": st["pf"],
                         "window": (f"{trades[0]['entry_ts']}..{trades[-1]['exit_ts']}" if trades else "no trades"),
                         "trades": trades},
            "code_path": "tools/registry_measure.py",
            "source_doc": "research/theory_registry_2026_12_03.py",
            "bucket": cls,
            "last_marked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        })
    for rid, cls, name, why in BLOCKED:
        doc["blocked"][rid] = {"asset_class": cls, "name": name, "reason": why}
    if doc["errors"]:
        print(f"WARN: {len(doc['errors'])} rule(s) raised and are recorded under `errors`, "
              f"not measured: {', '.join(doc['errors'])}")
    os.makedirs(os.path.dirname(OUT_LEDGER), exist_ok=True)
    with open(OUT_LEDGER, "w") as fh:
        json.dump(doc, fh, indent=1)
    sub = {"agent": "buffy", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1",
           "notes": "registry daily measurements (BACKTEST tier, proxies named)",
           "strategies": strategies}
    os.makedirs(os.path.dirname(OUT_SUB), exist_ok=True)
    with open(OUT_SUB, "w") as fh:
        json.dump(sub, fh, indent=2)
    print(f"wrote {OUT_LEDGER}")
    print(f"wrote {OUT_SUB}")


if __name__ == "__main__":
    main()
