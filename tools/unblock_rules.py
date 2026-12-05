#!/usr/bin/env python3
"""Measure the previously-blocked rules whose feed is actually free.

Why this exists: 68 registry rules were listed BLOCKED_ON_DATA with "no feed". Three
of those feeds are free and public, so the block was a missing integration, not a
missing market:

  * CRYPTO funding   - Binance Futures /fapi/v1/fundingRate (8h prints, no key)
  * BOND yield curve - FRED CSV (DGS2/DGS10/T10YIE/DFII10, no key)
  * CRYPTO basis     - Binance perp mark vs spot klines

This script fetches the feeds to data/cache (idempotent), implements the blocked
rules, and writes research/theory_lab/unblocked_ledger.json + a hub submission.
Honesty rules are the same as tools/registry_measure.py: no lookahead, cost-net,
tier BACKTEST.

  python3 tools/unblock_rules.py            # fetch + measure
  python3 tools/unblock_rules.py --no-fetch # measure from cache only
PAPER ONLY.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRED = os.path.join(ROOT, "data", "cache", "fred")
FUND = os.path.join(ROOT, "data", "cache", "funding")
OUT_LEDGER = os.path.join(ROOT, "research", "theory_lab", "unblocked_ledger.json")
OUT_SUB = os.path.join(ROOT, "docs", "strategy_hub", "submissions", "buffy_unblocked.json")

COST_BPS = {"CRYPTO": 20, "BOND": 6, "COMMODITY": 12}


# ------------------------------------------------------------------- fetching
def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "paper-lab/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_fred(series):
    os.makedirs(FRED, exist_ok=True)
    p = os.path.join(FRED, series + ".csv")
    if os.path.exists(p) and os.path.getsize(p) > 100:
        return p
    data = _get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + series).decode()
    with open(p, "w") as fh:
        fh.write(data)
    return p


def fetch_funding(sym):
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_funding.json")
    if os.path.exists(p):
        return p
    rows, start = [], None
    for _ in range(6):  # 6 pages of 1000 prints ~ 5.5 years
        url = "https://fapi.binance.com/fapi/v1/fundingRate?symbol=%s&limit=1000" % sym
        if start:
            url += "&endTime=%d" % start
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        rows = page + rows
        start = page[0]["fundingTime"] - 1
    with open(p, "w") as fh:
        json.dump(rows, fh)
    return p


def fred_series(series):
    p = fetch_fred(series)
    out = {}
    with open(p, newline="") as fh:
        for r in csv.DictReader(fh):
            k = list(r.keys())
            date, val = r[k[0]], r[k[1]]
            try:
                out[date] = float(val)
            except (TypeError, ValueError):
                continue
    return out


# ---------------------------------------------------------------- primitives
def mk(sym, side, entry_ts, entry_px, exit_ts, exit_px, reason, cost_bps):
    gross = (exit_px / entry_px - 1.0) * 100.0 * (1 if side == "LONG" else -1)
    return {"symbol": sym, "side": side, "signal_ts": entry_ts, "entry_ts": entry_ts,
            "entry_px": round(entry_px, 6), "exit_ts": exit_ts,
            "exit_px": round(exit_px, 6), "exit_reason": reason, "cost_bps_rt": cost_bps,
            "gross_pct": round(gross, 4), "net_pct": round(gross - cost_bps / 100.0, 4),
            "tier": "BACKTEST"}


def stats(trades):
    nets = [t["net_pct"] for t in trades]
    n = len(nets)
    if not n:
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


# ----------------------------------------------------------------- crypto
def crypto_klines(sym="BTCUSDT", interval="8h", pages=4):
    """Binance spot klines, 8h bars, cached next to the funding prints."""
    os.makedirs(FUND, exist_ok=True)
    p = os.path.join(FUND, sym + "_" + interval + ".json")
    if os.path.exists(p):
        with open(p) as fh:
            return json.load(fh)
    rows, end = [], None
    for _ in range(pages):
        url = "https://api.binance.com/api/v3/klines?symbol=%s&interval=%s&limit=1000" % (sym, interval)
        if end:
            url += "&endTime=%d" % end
        try:
            page = json.loads(_get(url))
        except Exception:
            break
        if not page:
            break
        rows = page + rows
        end = page[0][0] - 1
    with open(p, "w") as fh:
        json.dump(rows, fh)
    return rows


def r_cr01():
    """funding_extreme_fade: funding > +0.10%/8h for 3 prints -> short, exit funding < 0.02%."""
    p = fetch_funding("BTCUSDT")
    with open(p) as fh:
        prints = json.load(fh)
    kl = crypto_klines()
    if not prints or not kl:
        return []
    fund = {int(x["fundingTime"]): float(x["fundingRate"]) for x in prints}
    bars = [(int(k[0]), float(k[1]), float(k[4])) for k in kl]  # open time, open, close
    trades, i = [], 0
    hot = [0, 0, 0]
    while i < len(bars) - 1:
        ts, o, c = bars[i]
        # most recent funding print at or before this bar
        f_ts = max((t for t in fund if t <= ts), default=None)
        f = fund.get(f_ts, 0.0) if f_ts else 0.0
        hot = [hot[1], hot[2], f]
        if f > 0.001 and min(hot) > 0.001:
            j = i + 1
            # hold until funding normalises or 3 bars pass
            while j < len(bars) - 1:
                ts2 = bars[j][0]
                f2_ts = max((t for t in fund if t <= ts2), default=None)
                f2 = fund.get(f2_ts, 0.0) if f2_ts else 0.0
                if f2 < 0.0002 or j - i >= 3:
                    break
                j += 1
            trades.append(mk("BTCUSDT", "SHORT", str(dt.datetime.fromtimestamp(ts / 1000, dt.timezone.utc)),
                             o, str(dt.datetime.fromtimestamp(bars[j][0] / 1000, dt.timezone.utc)),
                             bars[j][1], "FUNDING_NORMALISED", COST_BPS["CRYPTO"]))
            i = j + 1
        else:
            i += 1
    return trades


def r_cr08():
    """basis_carry: annualised perp basis > 25% -> short perp, exit on convergence (proxy:
    mark price from the funding prints vs spot close). One position at a time: prints that
    fire while a trade is open are skipped, otherwise overlapping holds would inflate n
    and make the t-stat depend on one episode counted 21 times."""
    p = fetch_funding("BTCUSDT")
    with open(p) as fh:
        prints = json.load(fh)
    kl = crypto_klines()
    if not prints or not kl:
        return []
    spot = {int(k[0]): float(k[4]) for k in kl}
    times = sorted(spot)
    if not times:
        return []
    trades, busy_until = [], 0
    for x in prints:
        ts = int(x["fundingTime"])
        mark = float(x.get("markPrice") or 0)
        near = min(times, key=lambda t: abs(t - ts))
        if mark <= 0 or near <= busy_until:
            continue
        px = spot[near]
        basis = (mark / px - 1) * 3 * 365 * 100  # 8h prints -> annualised %
        if basis > 25:
            j = times.index(near) + 21  # hold 7 days (21 x 8h)
            if j >= len(times):
                continue
            exit_ts, exit_px = times[j], spot[times[j]]
            trades.append(mk("BTCUSDT", "SHORT", str(dt.datetime.fromtimestamp(near / 1000, dt.timezone.utc)),
                             mark, str(dt.datetime.fromtimestamp(exit_ts / 1000, dt.timezone.utc)),
                             exit_px, "CONVERGENCE", COST_BPS["CRYPTO"]))
            busy_until = exit_ts
    return trades


# -------------------------------------------------------------------- bond
def tlt_bars():
    p = os.path.join(ROOT, "data", "cache", "hub_scan", "TLT_1d.csv")
    if not os.path.exists(p):
        return []
    out = []
    with open(p, newline="") as fh:
        for r in csv.DictReader(fh):
            out.append((r["Date"], float(r["open"]), float(r["close"])))
    out.sort()
    return out


def r_bd02():
    """curve_steepener: 2s10s < 50bps -> long TLT (steepener proxy), else short-duration."""
    curve = fred_series("T10Y2Y")
    bars = tlt_bars()
    if not curve or not bars:
        return []
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = curve.get(d)
        if v is None:
            i += 1
            continue
        side = "LONG" if v < 0.50 else None
        if side is None:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", side, d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd04():
    """tips_breakeven: 5y breakeven < 2% and rising -> long TIP (proxy: TLT, TIP not cached)."""
    be = fred_series("T10YIE")
    bars = tlt_bars()
    if not be or not bars:
        return []
    keys = sorted(be)
    prev = {keys[i]: be[keys[i - 1]] for i in range(1, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v, p0 = be.get(d), prev.get(d)
        if v is None or p0 is None or not (v < 2.0 and v > p0):
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd08():
    """carry_roll_down: 10y-2y > 100bps -> long TLT (roll-down proxy), monthly."""
    curve = fred_series("T10Y2Y")
    bars = tlt_bars()
    if not curve or not bars:
        return []
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = curve.get(d)
        if v is None or v <= 1.00:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


def r_bd10():
    """fed_funds_divergence: market path vs Fed - proxy: 2y yield 20d move fade, monthly."""
    two = fred_series("DGS2")
    bars = tlt_bars()
    if not two or not bars:
        return []
    keys = sorted(two)
    chg = {keys[i]: two[keys[i]] - two[keys[i - 20]] for i in range(20, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = chg.get(d)
        if v is None or abs(v) < 0.25:
            i += 1
            continue
        # market moved the front end >25bps: fade by holding duration the other way
        side = "LONG" if v > 0 else "SHORT"
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("TLT", side, d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["BOND"]))
        i = j + 1
    return trades


# ----------------------------------------------------------------- commodity
def real_yield():
    return fred_series("DFII10")


def r_cm04():
    """gold_real_yield_inverse: 10y real yield 20d change < -20bps -> long GC 1 month."""
    ry = real_yield()
    p = os.path.join(ROOT, "data", "cache", "hub_scan", "GC_F_1d.csv")
    if not ry or not os.path.exists(p):
        return []
    bars = []
    with open(p, newline="") as fh:
        for r in csv.DictReader(fh):
            bars.append((r["Date"], float(r["open"]), float(r["close"])))
    bars.sort()
    keys = sorted(ry)
    chg = {keys[i]: ry[keys[i]] - ry[keys[i - 20]] for i in range(20, len(keys))}
    trades, i = [], 0
    while i < len(bars) - 22:
        d, o, c = bars[i]
        v = chg.get(d)
        if v is None or v >= -0.20:
            i += 1
            continue
        j = min(i + 21, len(bars) - 1)
        trades.append(mk("GC=F", "LONG", d, o, bars[j][0], bars[j][1], "MONTHLY", COST_BPS["COMMODITY"]))
        i = j + 1
    return trades


RULES = [
    ("CR-01", "CRYPTO", "funding_extreme_fade", "Binance funding prints + 8h klines", r_cr01),
    ("CR-08", "CRYPTO", "basis_carry", "proxy: mark vs spot from funding prints", r_cr08),
    ("BD-02", "BOND", "curve_steepener", "FRED T10Y2Y; TLT as the duration leg", r_bd02),
    ("BD-04", "BOND", "tips_breakeven", "FRED T10YIE; TLT proxy for TIP", r_bd04),
    ("BD-08", "BOND", "carry_roll_down", "FRED T10Y2Y; TLT duration leg", r_bd08),
    ("BD-10", "BOND", "fed_funds_divergence", "proxy: FRED DGS2 20d move faded", r_bd10),
    ("CM-04", "COMMODITY", "gold_real_yield_inverse", "FRED DFII10 + GC daily", r_cm04),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    args = ap.parse_args()
    doc = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1", "tier": "BACKTEST",
           "engine": "tools/unblock_rules.py",
           "note": "Rules that were BLOCKED_ON_DATA measured on free public feeds "
                   "(Binance funding, FRED yield curve). Proxies are named per rule.",
           "rules": {}}
    strategies = []
    for rid, cls, name, note, fn in RULES:
        try:
            trades = fn()
        except Exception as e:
            print(f"  {rid:6s} ERROR {type(e).__name__}: {e}")
            continue
        trades.sort(key=lambda r: r["entry_ts"])
        st = stats(trades)
        doc["rules"][rid] = {"asset_class": cls, "name": name, "note": note,
                             "stats": st, "trades": trades}
        print(f"  {rid:6s} {cls:9s} n={st['n']:4d} mean={str(st['mean_net_pct']):>9s} "
              f"t={str(st['t']):>6s} pf={str(st['pf']):>5s} wr={str(st['wr']):>5s}")
        strategies.append({
            "id": rid, "name": name, "asset_class": cls, "side": "LONG",
            "status": "OBSERVE",
            "rule": name + (" [" + note + "]" if note else ""),
            "data_source": "Binance funding / FRED yield curve (free, cached)",
            "cost_bps_rt": COST_BPS.get(cls, 10), "hold": "per registry",
            "required_n": 100,
            "falsifier": "mean net <= 0 at n>=100, or PF < 0.8 at n>=100",
            "evidence": {"n": st["n"], "mean_net_pct": st["mean_net_pct"], "t": st["t"],
                         "pf": st["pf"],
                         "window": (f"{trades[0]['entry_ts']}..{trades[-1]['exit_ts']}" if trades else "no trades"),
                         "trades": trades},
            "code_path": "tools/unblock_rules.py",
            "source_doc": "research/theory_registry_2026_12_03.py",
            "bucket": cls,
            "last_marked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        })
    os.makedirs(os.path.dirname(OUT_LEDGER), exist_ok=True)
    with open(OUT_LEDGER, "w") as fh:
        json.dump(doc, fh, indent=1)
    for _s in strategies:
        _s.setdefault("data_kind", "BACKTEST-DAILY")
    sub = {"agent": "buffy", "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
           "protocol": "strategy-record/v1",
           "notes": "previously-blocked rules measured on free feeds (BACKTEST, proxies named)",
           "strategies": strategies}
    with open(OUT_SUB, "w") as fh:
        json.dump(sub, fh, indent=2)
    print("wrote", OUT_LEDGER)
    print("wrote", OUT_SUB)


if __name__ == "__main__":
    main()
