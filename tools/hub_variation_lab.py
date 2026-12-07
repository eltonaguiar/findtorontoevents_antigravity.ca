#!/usr/bin/env python3
"""Variation lab: slightly tweaked entry criteria, measured with the multiplicity stated.

Why this exists. "Try a few tweaks" is how a backtest becomes a lie: with 15 variants
at t>=2 you expect ~0.4 false positives by chance alone, and the winner you publish is
the winner *because* you looked. So the lab does three things a normal sweep does not:

  1. It fixes the trial count and prints the Bonferroni-style t a variant must beat,
     not just the t it scored.
  2. It re-prices every variant at 2x the assumed cost, because a mean-reversion edge
     that dies at 6 bps is a cost estimate, not an edge.
  3. It never promotes. The output is a shortlist for a FORWARD run, and the JSON says
     in-sample in every row.

Families (both are existing rows on the hub, so the tweaks are variations, not new ideas):
  z_fade  - HERMES-02 lineage: long when z<-T, short when z>T, exit when z crosses 0.
  rsi2    - HERMES-01 lineage: long when RSI(2)<X, exit when RSI(2)>50.

Run:
  python3 tools/hub_variation_lab.py --out docs/strategy_hub/variations.json
"""
import argparse
import json
import math
import os
from datetime import datetime, timezone
from statistics import NormalDist

import pandas as pd
import yfinance as yf

SYMBOLS = ["EURUSD=X", "GBPUSD=X", "NZDUSD=X", "USDCAD=X",
           "USDCHF=X", "AUDUSD=X", "USDJPY=X"]
FUT_SYMBOLS = ["ES=F", "NQ=F", "CL=F", "GC=F"]  # FU-06 lineage
FUT_COST_BPS = 6.0
START = "2019-01-01"
FORWARD_AFTER = "2026-10-20"  # day after the last trade in the 86-trade HERMES-02 ledger
COST_BPS = 3.0

# Per-asset-class round-trip cost (bps) used by the forward engines
# (hub_prereg_forward.py). A test's own explicit cost wins; otherwise the class
# table decides. OPTIONS added (VXX/ETN); FOREX tightened to 0.2 bps.
COST = {"EQUITY": 10, "ETF": 8, "FOREX": 0.2, "OPTIONS": 15, "CRYPTO": 20,
        "MEMECOIN": 60, "BOND": 6, "COMMODITY": 12}


_START_TOL_DAYS = 7


def _naive(ts):
    ts = pd.Timestamp(ts)
    return ts.tz_localize(None) if ts.tz is not None else ts


def fetch(sym, start, cache, volume=False):
    """Daily bars. volume=True keeps Volume and uses its own cache namespace, so a
    volume-less cache file can never be silently reused by a rule that needs volume.

    A cache file records no requested window, so a file written for a LATER start used to
    be reused for an earlier one and silently truncated history (observed: a 2026-12-window
    cache cut a 2019-start recompute from 144 trades to 2). A cached frame that does not
    reach back to `start` (7-day tolerance for weekends/holidays) is therefore refetched
    once. If the refetch still does not reach it, the symbol itself has no earlier bars:
    the actual first bar is printed rather than silently assumed.
    """
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, ("v_" if volume else "") + sym.replace("=", "_") + ".csv")
    cols = ["Open", "High", "Low", "Close"] + (["Volume"] if volume else [])
    want = _naive(pd.Timestamp(start))
    df = None
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        first = _naive(pd.to_datetime(df.index).min())
        if first > want + pd.Timedelta(days=_START_TOL_DAYS):
            print("CACHE TOO SHORT %s starts %s, %s requested - refetching"
                  % (sym, first.date(), want.date()), flush=True)
            df = None
    if df is None:
        df = yf.download(sym, start=start, auto_adjust=False, progress=False)
        if getattr(df.columns, "nlevels", 1) > 1:
            df.columns = [c[0] for c in df.columns]
        df = df[cols].dropna()
        df.to_csv(path)
        df.index = pd.to_datetime(df.index)
        first = _naive(df.index.min()) if len(df) else None
        if first is not None and first > want + pd.Timedelta(days=_START_TOL_DAYS):
            print("SHORT HISTORY %s starts %s (%s requested) - symbol has no earlier bars"
                  % (sym, first.date(), want.date()), flush=True)
    idx = pd.to_datetime(df.index)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_localize(None)
    df.index = idx
    return df.sort_index()


def _trade(entry_i, exit_i, df, pos, cost_bps):
    close = df["Close"].astype(float)
    ep, xp = float(close.iloc[entry_i]), float(close.iloc[exit_i])
    gross = (xp / ep - 1.0) * 100.0 * pos
    return {"entry_ts": str(df.index[entry_i].date()),
            "exit_ts": str(df.index[exit_i].date()),
            "side": "LONG" if pos > 0 else "SHORT",
            "entry_px": round(ep, 6), "exit_px": round(xp, 6),
            "gross_pct": round(gross, 4),
            "net_pct": round(gross - cost_bps / 100.0, 4)}


def z_fade(df, lookback, thresh, cost_bps, after=None):
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    trades, pos, entry_i = [], 0, None
    for i in range(lookback, len(df)):
        if after is not None and df.index[i] <= after:
            continue
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            trades.append(_trade(entry_i, i, df, pos, cost_bps))
            pos = 0
    return trades


def trend_vol(df, sma_len, vol_pct, cost_bps, after=None):
    """FU-06 lineage: long when close > SMA(sma_len) and 20d vol below its percentile.

    vol_pct = 100 means no volatility cap (the base rule with the filter switched off).
    """
    close = df["Close"].astype(float)
    sma = close.rolling(sma_len).mean()
    vol = close.pct_change().rolling(20).std() * math.sqrt(252)
    cap = (pd.Series(float("inf"), index=close.index) if vol_pct >= 100
           else vol.rolling(252).quantile(vol_pct / 100.0))
    pos, entry_i, trades = 0, None, []
    for i in range(max(sma_len, 272), len(df)):
        if after is not None and df.index[i] <= after:
            continue
        c, s, v, cp = close.iloc[i], sma.iloc[i], vol.iloc[i], cap.iloc[i]
        if pd.isna(s) or pd.isna(v) or pd.isna(cp):
            continue
        if pos == 0:
            if c > s and v < cp:
                pos, entry_i = 1, i
        elif c < s:
            trades.append(_trade(entry_i, i, df, 1, cost_bps))
            pos = 0
    return trades


def rsi_series(close, period=2):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1.0 / period, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1.0 / period, adjust=False).mean()
    return 100.0 - 100.0 / (1.0 + up / dn.replace(0, float("nan")))


def rsi2_long(df, entry_below, cost_bps, after=None):
    close = df["Close"].astype(float)
    r = rsi_series(close, 2)
    trades, entry_i = [], None
    for i in range(3, len(df)):
        if after is not None and df.index[i] <= after:
            continue
        ri = r.iloc[i]
        if pd.isna(ri):
            continue
        if entry_i is None and ri < entry_below:
            entry_i = i
        elif entry_i is not None and ri > 50:
            trades.append(_trade(entry_i, i, df, 1, cost_bps))
            entry_i = None
    return trades


def metrics(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if n == 0:
        return {"n": 0}
    mean = sum(nets) / n
    sd = (sum((x - mean) ** 2 for x in nets) / (n - 1)) ** 0.5 if n > 1 else 0.0
    t = mean / (sd / math.sqrt(n)) if sd else None
    gains = sum(x for x in nets if x > 0)
    losses = abs(sum(x for x in nets if x <= 0))
    eq, peak, mdd = 1.0, 1.0, 0.0
    for x in nets:
        eq *= 1 + x / 100.0
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    dates = sorted(t["exit_ts"] for t in trades)
    return {"n": n, "mean_net_pct": round(mean, 4),
            "t": round(t, 2) if t is not None else None,
            "win_pct": round(100.0 * sum(1 for x in nets if x > 0) / n, 1),
            "pf": round(gains / losses, 2) if losses else None,
            "compounded_pct": round((eq - 1) * 100, 1),
            "max_dd_pct": round(mdd * 100, 1),
            "first": dates[0] if dates else None, "last": dates[-1] if dates else None}


def bonferroni_t(trials, alpha=0.05):
    """Two-sided t a variant must beat for the family of `trials` to hold at alpha."""
    return round(NormalDist().inv_cdf(1 - alpha / (2.0 * max(1, trials))), 2)


def z_state(df, lookback, thresh):
    """Position the z_fade variant would still hold at the last bar (None if flat).

    A forward read that only counts CLOSED trades says '0 trades' on a rule that is
    currently long - which is exactly the case here - so the open leg is reported.
    """
    close = df["Close"].astype(float)
    z = (close - close.rolling(lookback).mean()) / close.rolling(lookback).std()
    pos, entry_i = 0, None
    for i in range(lookback, len(df)):
        zi = z.iloc[i]
        if pd.isna(zi):
            continue
        if pos == 0:
            if zi <= -thresh:
                pos, entry_i = 1, i
            elif zi >= thresh:
                pos, entry_i = -1, i
        elif (pos == 1 and zi >= 0) or (pos == -1 and zi <= 0):
            pos = 0
    if pos:
        return {"side": "LONG" if pos > 0 else "SHORT",
                "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(float(close.iloc[entry_i]), 6),
                "z_last": round(float(z.iloc[-1]), 2)}
    return None


def rsi_state(df, entry_below):
    close = df["Close"].astype(float)
    r = rsi_series(close, 2)
    entry_i = None
    for i in range(3, len(df)):
        ri = r.iloc[i]
        if pd.isna(ri):
            continue
        if entry_i is None and ri < entry_below:
            entry_i = i
        elif entry_i is not None and ri > 50:
            entry_i = None
    if entry_i is not None:
        return {"side": "LONG", "entry_ts": str(df.index[entry_i].date()),
                "entry_px": round(float(close.iloc[entry_i]), 6),
                "rsi_last": round(float(r.iloc[-1]), 1)}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/strategy_hub/variations.json")
    ap.add_argument("--cache", default="/tmp/hub_var_cache")
    ap.add_argument("--start", default=START)
    args = ap.parse_args()

    frames = {}
    for sym in SYMBOLS + FUT_SYMBOLS:
        try:
            frames[sym] = fetch(sym, args.start, args.cache)
        except Exception as e:  # a missing symbol must not silently shrink the universe
            print("FETCH FAILED", sym, e)
    if not frames:
        raise SystemExit("no bars fetched")
    # Each family must be measured on its own universe: pooling FX into a futures
    # trend rule (or the reverse) mixes two different edges into one mean.
    fx_frames = {s: frames[s] for s in SYMBOLS if s in frames}
    fut_frames = {s: frames[s] for s in FUT_SYMBOLS if s in frames}

    z_values = [(lb, th) for lb in (100, 200, 300) for th in (0.75, 1.0, 1.25, 1.5)]
    zv = []
    for lb, th in z_values:
        trades, trades2x = [], []
        for sym, df in fx_frames.items():
            trades += z_fade(df, lb, th, COST_BPS)
            trades2x += z_fade(df, lb, th, COST_BPS * 2)
        m = metrics(trades)
        m.update({"family": "z_fade", "lookback": lb, "threshold": th,
                  "universe": sorted(fx_frames),
                  "mean_2x_cost_pct": metrics(trades2x).get("mean_net_pct"),
                  "variants_tested": len(z_values)})
        zv.append(m)

    t_values = [(sma, vp) for sma in (100, 200) for vp in (50, 60, 80, 100)]
    tv = []
    fut_frames = {s: frames[s] for s in FUT_SYMBOLS if s in frames}
    for sma_len, vp in t_values:
        trades, trades2x = [], []
        for sym, df in fut_frames.items():
            trades += trend_vol(df, sma_len, vp, FUT_COST_BPS)
            trades2x += trend_vol(df, sma_len, vp, FUT_COST_BPS * 2)
        m = metrics(trades)
        m.update({"family": "trend_vol", "sma": sma_len, "vol_pct": vp,
                  "universe": sorted(fut_frames),
                  "mean_2x_cost_pct": metrics(trades2x).get("mean_net_pct"),
                  "variants_tested": len(t_values)})
        tv.append(m)

    r_values = [5, 10, 15]
    rv = []
    for x in r_values:
        trades, trades2x = [], []
        for sym, df in fx_frames.items():
            trades += rsi2_long(df, x, COST_BPS)
            trades2x += rsi2_long(df, x, COST_BPS * 2)
        m = metrics(trades)
        m.update({"family": "rsi2", "entry_below": x, "universe": sorted(fx_frames),
                  "mean_2x_cost_pct": metrics(trades2x).get("mean_net_pct"),
                  "variants_tested": len(r_values)})
        rv.append(m)

    for fam, rows in (("z_fade", zv), ("rsi2", rv), ("trend_vol", tv)):
        thr = bonferroni_t(len(rows))
        for r in rows:
            r["bonferroni_t"] = thr
            r["promotable_in_sample"] = bool(
                (r.get("n") or 0) >= 100 and (r.get("t") or 0) >= thr
                and (r.get("mean_2x_cost_pct") or 0) > 0)

    def _rank(r):
        return (-(r.get("t") or 0), -(r.get("n") or 0))

    # Shortlist rule fixed before looking: best t among variants with n>=100 and a
    # positive mean at 2x cost, max two per family.
    shortlist = []
    for fam, rows in (("z_fade", zv), ("rsi2", rv), ("trend_vol", tv)):
        ok = [r for r in rows if (r.get("n") or 0) >= 100
              and (r.get("mean_2x_cost_pct") or 0) > 0]
        shortlist += sorted(ok, key=_rank)[:2]

    forward = {}
    for fam, params in (("z_fade", (200, 1.0)), ("rsi2", (10,)), ("trend_vol", (200, 60))):
        trades = []
        pool = fut_frames if fam == "trend_vol" else fx_frames
        for sym, df in pool.items():
            if fam == "z_fade":
                trades += z_fade(df, params[0], params[1], COST_BPS,
                                 after=pd.Timestamp(FORWARD_AFTER))
            elif fam == "rsi2":
                trades += rsi2_long(df, params[0], COST_BPS,
                                    after=pd.Timestamp(FORWARD_AFTER))
            else:
                trades += trend_vol(df, params[0], params[1], FUT_COST_BPS,
                                    after=pd.Timestamp(FORWARD_AFTER))
        opens = []
        for sym, df in pool.items():
            st = (z_state(df, params[0], params[1]) if fam == "z_fade"
                  else rsi_state(df, params[0]) if fam == "rsi2" else None)
            if st:
                opens.append(dict(st, symbol=sym))
        m = metrics(trades)
        m.update({"params": params, "after": FORWARD_AFTER,
                  "verdict": ("INSUFFICIENT_N" if (m.get("n") or 0) < 30 else "MEASURED"),
                  "open_positions": opens, "trades": trades[:12]})
        forward[fam] = m

    payload = {
        "protocol": "hub-variation-lab/1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "paper_only": True,
        "disclaimer": "PAPER ONLY - in-sample variation sweep, not evidence, not advice",
        "method": (
            "Daily bars from yfinance. z_fade: z=(close-SMA_lookback)/std, long z<-T, "
            "short z>T, exit when z crosses 0. rsi2: long RSI(2)<X, exit RSI(2)>50. "
            "Entries/exits at the daily close; net = gross - cost_bps/100 per round trip. "
            "Every variant is re-measured at 2x cost. t is the per-trade t of the pooled "
            "mean; the Bonferroni threshold is the t a variant must beat for the family to "
            "hold at alpha=0.05 across the trials actually run."),
        "data": {"source": "yfinance daily", "symbols": sorted(frames),
                 "from": str(min(df.index[0] for df in frames.values()).date()),
                 "to": str(max(df.index[-1] for df in frames.values()).date()),
                 "cost_bps_rt": COST_BPS},
        "families": [
            {"name": "z_fade", "trials": len(zv), "bonferroni_t": bonferroni_t(len(zv)),
             "variants": sorted(zv, key=_rank)},
            {"name": "rsi2", "trials": len(rv), "bonferroni_t": bonferroni_t(len(rv)),
             "variants": sorted(rv, key=_rank)},
            {"name": "trend_vol", "trials": len(tv), "bonferroni_t": bonferroni_t(len(tv)),
             "variants": sorted(tv, key=_rank)},
        ],
        "shortlist": shortlist,
        "forward": forward,
        "caveats": [
            "In-sample. The variants were run on the same bars; a top t is inflated by "
            "selection and is not a forward measurement.",
            "The keep rule was fixed before the run (n>=100, positive at 2x cost, top t, max 2 "
            "per family) so the shortlist is reproducible, but it is still a selection over "
            "the same data.",
            "This is a re-implementation of the published rules, not the original engine that "
            "produced the hub's HERMES-01/02 ledgers, so absolute numbers will differ.",
            "Forward rows here are a first read, not proof: anything under 30 trades is "
            "labelled INSUFFICIENT_N and cannot support a promotion.",
        ],
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as fh:
        json.dump(payload, fh, indent=2)

    print("bars:", {k: len(v) for k, v in frames.items()})
    for fam in payload["families"]:
        print("\n%s: %d trials, must beat t=%.2f" % (fam["name"], fam["trials"], fam["bonferroni_t"]))
        for r in fam["variants"][:6]:
            keys = [k for k in ("lookback", "threshold", "entry_below") if k in r]
            label = " ".join("%s=%s" % (k, r[k]) for k in keys)
            print("  %-22s n=%-4d mean=%+.3f t=%s 2x=%s w=%s pf=%s" % (
                label, r["n"], r["mean_net_pct"], r["t"], r["mean_2x_cost_pct"],
                r["win_pct"], r["pf"]))
    print("\nshortlist:", [(r["family"], {k: r[k] for k in ("lookback", "threshold", "entry_below")
                                          if k in r}, r["t"]) for r in shortlist])
    print("forward:", {k: (v.get("n"), v.get("mean_net_pct"), v.get("verdict"))
                       for k, v in forward.items()})
    print("wrote", args.out)


if __name__ == "__main__":
    main()
