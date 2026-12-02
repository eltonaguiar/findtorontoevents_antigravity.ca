#!/usr/bin/env python3
"""Hourly multi-family pick lab: which signal source actually works, per asset class.

Each cycle:
  1. Detects which markets are open right now (UTC clock).
  2. For every open class, scores a fixed universe with FOUR independent signal
     families: analyst revisions, technicals, chart patterns, fundamentals.
  3. Emits a few picks per class per family, with entry at the live price and
     ATR-derived TP/SL, cost-adjusted by class.
  4. Resolves every previously open pick against live prices (TP/SL/time exit).

The point is not to find alpha on day one. It is to accumulate paired
per-family records on the SAME symbols at the SAME time, so that after a few
dozen observations we can say which family beats which, rather than guessing.

Ledger: reports/hourly_edge_lab/picks.jsonl      (every emitted pick)
        reports/hourly_edge_lab/resolved.jsonl   (closed picks, net of cost)

Modes:
  --cycle     run one full cycle (pick + resolve)          [default]
  --report    score the ledger by family/class, no fetching
  --rebuild-resolved  re-derive every closed pick from 1-minute bars, after a
                      resolver change, and rewrite resolved.jsonl
  --self-test run with synthetic data, no network

Deliberately NOT wired to smart_picks_engine or check_active_picks.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import statistics as st
import sys
import time
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

warnings.filterwarnings("ignore")

REPO = Path(__file__).resolve().parent.parent
LAB = REPO / "reports" / "hourly_edge_lab"
PICKS = LAB / "picks.jsonl"
RESOLVED = LAB / "resolved.jsonl"
CACHE = LAB / "cache"

# Cost per round trip, basis points. Crypto is dearer (fees+slippage), FX cheapest.
COST_BP = {"EQUITY": 10.0, "CRYPTO": 20.0, "FOREX": 4.0}
# Family-defined holding limit, in hours, before a time exit. Kept as the
# fallback for rows written before books existed; new picks carry their own hold.
MAX_HOLD_H = {"EQUITY": 30.0, "CRYPTO": 30.0, "FOREX": 30.0}

# Book geometry (H-283). Every pick stores its own tp/sl/max_hold_h, so changing
# this cannot rewrite a cohort that is already running: g1 resolves on the numbers
# it was booked with. Each row carries its `book` and scoring buckets by it, so g1
# and g2 are never pooled into one family x class verdict.
BOOKS = {
    # g1 = H-282's book. TP 1xATR against SL 2xATR breaks even only at a 66.7%
    # hit rate *before* costs, so a real 55-60% hourly edge still scores negative.
    "g1": {"tp_atr": 1.0, "sl_atr": 2.0, "hold_h": 30.0},
    # g2 = H-283's arm. 2:1 breaks even at 33.3%, and a 6 h horizon lets an
    # hourly edge be judged on an hourly clock instead of a 30-hour one.
    "g2": {"tp_atr": 2.0, "sl_atr": 1.0, "hold_h": 6.0},
}
# New picks are booked into g2. LAB_BOOK=g1 restarts the H-282 geometry.
ACTIVE_BOOK = os.environ.get("LAB_BOOK") or "g2"
# Per-family conviction threshold on the -1..+1 score, and picks per class.
THRESHOLD = {"analyst": 0.25, "technical": 0.30, "pattern": 0.35, "fundamental": 0.25}
PICKS_PER_FAMILY = 2

UNIVERSE = {
    "EQUITY": ["AAPL", "MSFT", "NVDA", "XOM", "JPM", "LLY", "UNH", "PG",
               "KO", "WMT", "CAT", "DIS", "AMD", "TSLA", "CVX"],
    "CRYPTO": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT",
               "DOGEUSDT", "ADAUSDT", "AVAXUSDT"],
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDCAD=X", "USDJPY=X",
              "AUDJPY=X", "EURJPY=X", "AUDUSD=X"],
}


# ---------------------------------------------------------------- market clock
def open_classes(now=None):
    """US equity RTH 13:30-20:00 UTC. Spot FX Sun 21:00 - Fri 21:00 UTC. Crypto 24/7."""
    now = now or datetime.now(timezone.utc)
    out = {"CRYPTO"}
    wd, hh = now.weekday(), now.hour + now.minute / 60.0
    if wd < 5 and 13.5 <= hh < 20.0:
        out.add("EQUITY")
    fx_open = (0 <= wd <= 3) or (wd == 4 and hh < 21.0) or (wd == 6 and hh >= 21.0)
    if fx_open:
        out.add("FOREX")
    return out


# ------------------------------------------------------------------- fetching
def _binance_klines(symbol, interval="1h", limit=300, start_time=None):
    import requests
    last = None
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    if start_time is not None:
        params["startTime"] = int(start_time)
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            r = requests.get(f"{host}/api/v3/klines", params=params, timeout=15)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"binance failed for {symbol}: {last}")


def _binance_price(symbol):
    import requests
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            r = requests.get(f"{host}/api/v3/ticker/price", params={"symbol": symbol}, timeout=10)
            r.raise_for_status()
            return float(r.json()["price"])
        except Exception:  # noqa: BLE001
            continue
    return None


def bars_for(symbol, klass):
    """Return list of dicts: {t, o, h, l, c, v}. Equity/FX via yfinance, crypto via Binance."""
    if klass == "CRYPTO":
        raw = _binance_klines(symbol)
        return [{"t": int(k[0]), "o": float(k[1]), "h": float(k[2]),
                 "l": float(k[3]), "c": float(k[4]), "v": float(k[5])} for k in raw]

    import yfinance as yf
    t = yf.Ticker(symbol)
    df = t.history(period="3mo", interval="1d", auto_adjust=False)
    if df is None or len(df) < 60:
        return []
    return [{"t": int(ts.timestamp() * 1000), "o": float(r["Open"]), "h": float(r["High"]),
             "l": float(r["Low"]), "c": float(r["Close"]), "v": float(r["Volume"])}
            for ts, r in df.iterrows()]


# ----------------------------------------------------------------- indicators
def ema(vals, n):
    k = 2.0 / (n + 1.0)
    out = [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(closes, n=14):
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    if len(gains) < n:
        return 50.0
    ag = sum(gains[:n]) / n
    al = sum(losses[:n]) / n
    for i in range(n, len(gains)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
    if al == 0:
        return 100.0
    rs = ag / al
    return 100.0 - 100.0 / (1.0 + rs)


def atr(bars, n=14):
    trs = []
    for i in range(1, len(bars)):
        h, l, pc = bars[i]["h"], bars[i]["l"], bars[i - 1]["c"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.0
    return sum(trs[-n:]) / min(n, len(trs))


def macd_hist(closes, fast=12, slow=26, sig=9):
    if len(closes) < slow + sig:
        return 0.0
    ef, es = ema(closes, fast), ema(closes, slow)
    line = [a - b for a, b in zip(ef, es)]
    s = ema(line, sig)
    return line[-1] - s[-1]


def pct(a, b):
    return (a / b - 1.0) if b else 0.0


def clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


# --------------------------------------------------------------------- signals
def sig_technical(bars):
    """Direction from trend + momentum + mean-reversion, each normalised to -1..1."""
    closes = [b["c"] for b in bars]
    e20, e50 = ema(closes, 20)[-1], ema(closes, 50)[-1]
    r = rsi(closes)
    mh = macd_hist(closes)
    a = atr(bars) or (closes[-1] * 0.01)
    mom20 = pct(closes[-1], closes[-21]) if len(closes) > 21 else 0.0
    trend = clip((e20 - e50) / a)
    macd_s = clip(mh / a)
    rev = clip((50.0 - r) / 25.0)          # oversold -> positive
    mom_s = clip(mom20 / 0.10)
    score = 0.35 * trend + 0.25 * macd_s + 0.20 * mom_s + 0.20 * rev
    return clip(score), {"rsi": r, "trend_atr": trend, "macd_atr": macd_s,
                         "mom20": mom20, "atr": a}


def sig_pattern(bars):
    """Candlestick geometry + breakout proximity. No external library needed."""
    if len(bars) < 30:
        return 0.0, {}
    last, prev = bars[-1], bars[-2]
    body = last["c"] - last["o"]
    rng = max(last["h"] - last["l"], 1e-9)
    upper = last["h"] - max(last["c"], last["o"])
    lower = min(last["c"], last["o"]) - last["l"]

    hits = {}
    # hammer / shooting star
    if lower > 2 * abs(body) and upper < 0.3 * rng:
        hits["hammer"] = 1.0
    if upper > 2 * abs(body) and lower < 0.3 * rng:
        hits["shooting_star"] = -1.0
    # bullish / bearish engulfing
    if prev["c"] < prev["o"] and last["c"] > last["o"] \
            and last["c"] > prev["o"] and last["o"] < prev["c"]:
        hits["bull_engulf"] = 1.0
    if prev["c"] > prev["o"] and last["c"] < last["o"] \
            and last["c"] < prev["o"] and last["o"] > prev["c"]:
        hits["bear_engulf"] = -1.0
    # range compression then expansion (squeeze breakout, Keltner-style)
    widths = [b["h"] - b["l"] for b in bars[-80:]]
    if len(widths) >= 40:
        recent = sum(widths[-10:]) / 10.0
        base = sum(widths[:-10]) / max(len(widths) - 10, 1)
        if base > 0 and recent < base * 0.7:
            hits["squeeze"] = 0.5 * (1 if body > 0 else -1)
    # 20-bar channel breakout
    hi20 = max(b["h"] for b in bars[-21:-1])
    lo20 = min(b["l"] for b in bars[-21:-1])
    if last["c"] > hi20:
        hits["break_high20"] = 1.0
    if last["c"] < lo20:
        hits["break_low20"] = -1.0

    score = clip(sum(hits.values()) / max(len(hits), 1)) if hits else 0.0
    return score, {"patterns": sorted(hits), "body_pct": body / rng}


def sig_analyst(symbol, klass):
    """Sell-side consensus, target upside, and 30-day upgrade/downgrade flow."""
    if klass != "EQUITY":
        return 0.0, {}
    import yfinance as yf
    t = yf.Ticker(symbol)
    comp = 0.0
    detail = {}
    try:
        rs = t.recommendations_summary
        if rs is not None and len(rs):
            row = rs.iloc[0]
            sb = float(row.get("strongBuy", 0)); b = float(row.get("buy", 0))
            h = float(row.get("hold", 0)); s = float(row.get("sell", 0))
            ss = float(row.get("strongSell", 0))
            tot = sb + b + h + s + ss
            if tot:
                mean = (5 * sb + 4 * b + 3 * h + 2 * s + 1 * ss) / tot
                comp = clip((mean - 3.0) / 1.5)
                detail["rating_mean"] = mean
                detail["n_analysts"] = int(tot)
    except Exception:  # noqa: BLE001
        pass
    try:
        px = float(t.analyst_price_targets["current"])
        mean_t = float(t.analyst_price_targets["mean"])
        if px and mean_t:
            up = mean_t / px - 1.0
            detail["target_upside"] = up
            comp += clip(up / 0.20) * 0.8
    except Exception:  # noqa: BLE001
        pass
    try:
        ud = t.upgrades_downgrades
        if ud is not None and len(ud):
            ud = ud.reset_index()
            tcol = "GradeDate" if "GradeDate" in ud.columns else ud.columns[0]
            dates = []
            for v in ud[tcol]:
                try:
                    dates.append(v.tz_localize(None) if hasattr(v, "tz_localize") else v)
                except Exception:  # noqa: BLE001
                    dates.append(None)
            recent = 0
            for i, d0 in enumerate(dates):
                if d0 is None:
                    continue
                if (datetime.now() - d0).days <= 30:
                    action = str(ud.iloc[i].get("Action", "")).lower()
                    recent += 1 if "up" in action else (-1 if "down" in action else 0)
            detail["net_revisions_30d"] = recent
            comp += clip(recent / 3.0) * 0.5
    except Exception:  # noqa: BLE001
        pass
    return clip(comp), detail


def sig_fundamental(symbol, klass):
    """Cheapness vs growth vs quality, from the info block. Equity only."""
    if klass != "EQUITY":
        return 0.0, {}
    import yfinance as yf
    try:
        i = yf.Ticker(symbol).info
    except Exception:  # noqa: BLE001
        return 0.0, {}
    detail, score = {}, 0.0
    pe = i.get("trailingPE") or 0
    fpe = i.get("forwardPE") or 0
    pm = i.get("profitMargins") or 0
    rg = i.get("revenueGrowth") or 0
    eg = i.get("earningsGrowth") or 0
    de = i.get("debtToEquity") or 0
    detail.update({"pe": pe, "forward_pe": fpe, "profit_margin": pm,
                   "revenue_growth": rg, "earnings_growth": eg, "debt_equity": de})
    if fpe and pe:
        score += clip((pe / fpe - 1.0) / 0.25) * 0.4        # earnings expected to grow
    score += clip(rg / 0.20) * 0.3
    score += clip(eg / 0.25) * 0.2
    score += clip(pm / 0.20) * 0.2
    if de:
        score -= clip((de - 100.0) / 200.0) * 0.2
    return clip(score), detail


FAMILIES = {"technical": sig_technical, "pattern": sig_pattern}


# ------------------------------------------------------------------- the cycle
def ensure_dirs():
    LAB.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    for p in (PICKS, RESOLVED):
        p.touch(exist_ok=True)


def read_jsonl(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def append_jsonl(path, row):
    with path.open("a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def live_price(symbol, klass):
    if klass == "CRYPTO":
        return _binance_price(symbol)
    import yfinance as yf
    try:
        df = yf.Ticker(symbol).history(period="1d", interval="1m")
        if df is not None and len(df):
            return float(df["Close"].iloc[-1])
    except Exception:  # noqa: BLE001
        pass
    try:
        return float(yf.Ticker(symbol).fast_info["lastPrice"])
    except Exception:  # noqa: BLE001
        return None


def _to_bars(raw):
    return [{"t": int(k[0]), "o": float(k[1]), "h": float(k[2]),
             "l": float(k[3]), "c": float(k[4]), "v": float(k[5])} for k in raw]


def intrabar_bars(symbol, klass, start_ms, end_ms=None):
    """1-minute bars from just before start_ms to now -- the window a TP/SL can
    be hit in.

    Sampling once an hour (the first version of this resolver) is not a fair
    measurement: it credits the overshoot past a TP as if it were a fill, and it
    never sees a touch that reverted before the next tick. Both flatter the
    ledger, so exits are now replayed from the bars the pick actually lived
    through. Any gap is reported via `exit_basis`, never silently smoothed over.
    """
    end_ms = end_ms or int(datetime.now(timezone.utc).timestamp() * 1000)
    if klass == "CRYPTO":
        out, cursor = [], max(0, int(start_ms) - 60_000)
        while cursor < end_ms:
            try:
                raw = _binance_klines(symbol, interval="1m", limit=1000,
                                      start_time=cursor)
            except Exception:  # noqa: BLE001
                break  # keep whatever pages we have; caller labels the basis
            if not raw:
                break
            out.extend(_to_bars(raw))
            if len(raw) < 1000:
                break
            cursor = int(raw[-1][0]) + 60_000
        return out

    import yfinance as yf
    try:
        df = yf.Ticker(symbol).history(period="5d", interval="1m", auto_adjust=False)
    except Exception:  # noqa: BLE001
        return []
    if df is None or not len(df):
        return []
    return [{"t": int(ts.timestamp() * 1000), "o": float(r["Open"]),
             "h": float(r["High"]), "l": float(r["Low"]), "c": float(r["Close"]),
             "v": float(r.get("Volume", 0) or 0)}
            for ts, r in df.iterrows()
            if int(ts.timestamp() * 1000) >= int(start_ms) - 60_000]


def exit_from_bars(pick, bars):
    """First TP/SL touch inside the holding window, else the time exit.

    Rules, all chosen against the lab rather than for it:
      * the fill is the LEVEL, not the overshoot -- a resting order takes its
        limit price; booking the extra cents is free alpha that nobody earned;
      * when TP and SL both trade inside the same minute the order is unknowable,
        so the loss is assumed to have come first;
      * bars opened before the entry are skipped (their ordering vs the entry is
        unknown), and a bar after the deadline is the time exit.
    Returns (reason, exit_price, exit_ms) or None while the pick is still live.
    """
    side, tp, sl = pick["side"], pick["tp"], pick["sl"]
    start_ms = int(datetime.fromisoformat(pick["opened_at"]).timestamp() * 1000)
    hold_h = float(pick.get("max_hold_h") or MAX_HOLD_H[pick["asset_class"]])
    deadline = start_ms + int(hold_h * 3600_000)
    for b in bars:
        if b["t"] < start_ms:
            continue
        if b["t"] > deadline:
            break
        if side == "LONG":
            hit_tp, hit_sl = b["h"] >= tp, b["l"] <= sl
        else:
            hit_tp, hit_sl = b["l"] <= tp, b["h"] >= sl
        if hit_sl:
            return "SL", sl, int(b["t"])
        if hit_tp:
            return "TP", tp, int(b["t"])
    for b in bars:
        if b["t"] >= deadline:
            return "TIME", float(b["c"]), int(b["t"])
    return None


def _resolve_one(pick, now, bar_cache, price_cache):
    """Exit fields for one pick, or None if it is still live.

    Intrabar replay first. A live-price sample is only the fallback for a pick we
    have no bars for, it is labelled `sampled`, and even there a TP is booked at
    the level instead of the overshoot.
    """
    start = datetime.fromisoformat(pick["opened_at"])
    start_ms = int(start.timestamp() * 1000)
    key = (pick["symbol"], pick["asset_class"], start_ms // 3_600_000)
    if key not in bar_cache:
        bar_cache[key] = intrabar_bars(pick["symbol"], pick["asset_class"], start_ms)
    bars = bar_cache[key]

    basis = "intrabar"
    hit = exit_from_bars(pick, bars) if bars else None
    if hit is None and not bars:
        basis = "sampled"
        k2 = (pick["symbol"], pick["asset_class"])
        if k2 not in price_cache:
            price_cache[k2] = live_price(*k2)
        px = price_cache[k2]
        if px is None:
            return None
        side = pick["side"]
        hit_tp = (px >= pick["tp"]) if side == "LONG" else (px <= pick["tp"])
        hit_sl = (px <= pick["sl"]) if side == "LONG" else (px >= pick["sl"])
        age_h = (now - start).total_seconds() / 3600.0
        hold_h = float(pick.get("max_hold_h") or MAX_HOLD_H[pick["asset_class"]])
        reason = "TP" if hit_tp else ("SL" if hit_sl else None)
        if reason is None and age_h >= hold_h:
            reason = "TIME"
        if reason is None:
            return None
        if reason == "TP":
            px = pick["tp"]  # level, not the sampled overshoot
        hit = (reason, px, int(now.timestamp() * 1000))
    if hit is None:
        return None

    reason, exit_px, exit_ms = hit
    side = pick["side"]
    raw = (exit_px / pick["entry"] - 1.0) * (1 if side == "LONG" else -1)
    net = raw - COST_BP[pick["asset_class"]] / 10000.0
    age_h = (exit_ms - start_ms) / 3600_000
    return {"closed": True, "closed_at": now.isoformat(), "exit": exit_px,
            "exit_reason": reason, "exit_basis": basis,
            "gross_pct": raw * 100.0, "net_pct": net * 100.0,
            "hours": round(age_h, 2),
            "hit_tp": reason == "TP", "hit_sl": reason == "SL"}


def resolve_open(now):
    """Close any pick that hit TP/SL or exceeded its holding window."""
    open_picks = [p for p in read_jsonl(PICKS) if not p.get("closed")]
    closed_ids = {r["pick_id"] for r in read_jsonl(RESOLVED)}
    bar_cache, price_cache = {}, {}
    n_closed, bases = 0, {}
    for p in open_picks:
        if p["pick_id"] in closed_ids:
            continue
        res = _resolve_one(p, now, bar_cache, price_cache)
        if not res:
            continue
        row = dict(p)
        row.update(res)
        append_jsonl(RESOLVED, row)
        n_closed += 1
        bases[res["exit_basis"]] = bases.get(res["exit_basis"], 0) + 1
    if bases:
        print("  exit basis: " + ", ".join(f"{k} {v}" for k, v in sorted(bases.items())))
    return n_closed


def rebuild_resolved(now):
    """Re-derive every closed pick from bar data and rewrite resolved.jsonl.

    Needed when the resolver itself was wrong: a ledger scored by a biased
    resolver has to be repairable, or the only honest option is to throw the
    history away. Idempotent -- rerunning it on unchanged data is a no-op.
    """
    bar_cache, price_cache, rows, bases = {}, {}, [], {}
    for p in read_jsonl(PICKS):
        res = _resolve_one(p, now, bar_cache, price_cache)
        if not res:
            continue
        row = dict(p)
        row.update(res)
        rows.append(row)
        bases[res["exit_basis"]] = bases.get(res["exit_basis"], 0) + 1
    tmp = RESOLVED.with_name(RESOLVED.name + ".tmp")
    tmp.write_text("".join(json.dumps(r, default=str) + "\n" for r in rows))
    tmp.replace(RESOLVED)
    try:
        label = RESOLVED.relative_to(REPO)
    except ValueError:  # tests point the ledger at a temp dir
        label = RESOLVED
    print(f"rebuilt {label}: {len(rows)} closed"
          + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(bases.items())) + ")"
             if bases else ""))
    return len(rows)


def collapse_candidates(cands):
    """One net bet per (class, symbol) per cycle -- H-282.

    Two arms taking opposite sides of the same instrument is not two bets: the
    position nets to ~zero while paying two round trips, and the scoreboard then
    counts both legs as independent family observations. Average the family
    scores, take the sign, and keep every contributing arm for attribution.
    """
    by = {}
    for c in cands:
        by.setdefault((c["asset_class"], c["symbol"]), []).append(c)
    out = []
    for (klass, sym), group in by.items():
        net_score = sum(g["score"] for g in group) / len(group)
        if abs(net_score) < 1e-12:
            continue  # arms cancel exactly: no position, no cost
        primary = max(group, key=lambda g: abs(g["score"]))
        out.append({
            "asset_class": klass, "symbol": sym,
            "side": "LONG" if net_score > 0 else "SHORT",
            "score": round(net_score, 4),
            "family": primary["family"],
            "families": sorted({g["family"] for g in group}),
            "family_scores": {g["family"]: g["score"] for g in group},
            "arms": len(group),
            "agreeing_arms": sum(1 for g in group
                                 if (g["score"] > 0) == (net_score > 0)),
            "entry": primary["entry"], "atr": primary["atr"],
            "detail": primary["detail"],
        })
    return sorted(out, key=lambda b: (b["asset_class"], -abs(b["score"])))


def emit_cycle(now):
    classes = open_classes(now)
    cycle_id = now.strftime("%Y-%m-%dT%H%MZ")
    print(f"cycle {cycle_id}  open: {sorted(classes)}")
    emitted, candidates = 0, []
    for klass in sorted(classes):
        # Fetch each symbol ONCE per cycle and share it across every family:
        # 4 families x 8 refetches per symbol was minutes of pointless network.
        ctx = {}
        for sym in UNIVERSE[klass]:
            try:
                b = bars_for(sym, klass)
                if not b:
                    continue
                bar_close = b[-1]["c"]
                # Entry MUST be the live quote, not yesterday's daily close: with a
                # market-open pick priced off the prior close, every P&L is measured
                # from the wrong starting point. ATR still comes from daily bars.
                px = live_price(sym, klass) or bar_close
                if bar_close and abs(px / bar_close - 1.0) > 0.15:
                    print(f"  ! {sym}: live {px:.6g} vs bar close {bar_close:.6g} "
                          f"({pct(px, bar_close)*100:+.1f}%) — possible stale/split data")
                last = px
                a = atr(b) or last * 0.01
                if a <= 0:
                    continue
                ctx[sym] = (b, last, a)
            except Exception as e:  # noqa: BLE001
                print(f"  ! bars/{sym}: {type(e).__name__}: {str(e)[:60]}")
        for fam, fn in list(FAMILIES.items()) + ([("analyst", None), ("fundamental", None)]):
            scored = []
            for sym, (bars, px, a) in ctx.items():
                try:
                    if fam in ("technical", "pattern"):
                        s, detail = fn(bars)
                    elif fam == "analyst":
                        s, detail = sig_analyst(sym, klass)
                    else:
                        s, detail = sig_fundamental(sym, klass)
                    scored.append((s, sym, px, a, detail))
                except Exception as e:  # noqa: BLE001
                    print(f"  ! {fam}/{sym}: {type(e).__name__}: {str(e)[:70]}")
                    continue
            if not scored:
                continue
            scored.sort(key=lambda x: -abs(x[0]))
            taken = 0
            for s, sym, px, a, detail in scored:
                if taken >= PICKS_PER_FAMILY:
                    break
                if abs(s) < THRESHOLD[fam]:
                    continue
                candidates.append({"asset_class": klass, "symbol": sym, "family": fam,
                                   "score": s, "entry": px, "atr": a, "detail": detail})
                taken += 1

    # H-282: collapse arms into one net bet per instrument, after every class and
    # family has been scored (opposite arms can come from different families).
    book = ACTIVE_BOOK
    geo = BOOKS[book]
    for bet in collapse_candidates(candidates):
        side = bet["side"]
        px, a = bet["entry"], bet["atr"]
        sign = 1.0 if side == "LONG" else -1.0
        tp = px + a * geo["tp_atr"] * sign
        sl = px - a * geo["sl_atr"] * sign
        row = {
            "pick_id": f"{cycle_id}-net-{bet['symbol']}",
            "cycle": cycle_id, "opened_at": now.isoformat(),
            "asset_class": bet["asset_class"], "family": bet["family"],
            "families": bet["families"], "family_scores": bet["family_scores"],
            "arms": bet["arms"], "agreeing_arms": bet["agreeing_arms"],
            "symbol": bet["symbol"], "side": side,
            "entry": px, "tp": tp, "sl": sl, "atr": a,
            "score": bet["score"], "cost_bp": COST_BP[bet["asset_class"]],
            "max_hold_h": geo["hold_h"], "book": book, "detail": bet["detail"],
        }
        append_jsonl(PICKS, row)
        emitted += 1
        print(f"  {row['asset_class']:6s} {row['family']:11s} {side:5s} "
              f"{row['symbol']:9s} @ {px:.5g} tp={tp:.5g} sl={sl:.5g} "
              f"score={bet['score']:+.2f} arms={bet['arms']} "
              f"{bet['families'] if bet['arms'] > 1 else ''}")
    return emitted


# ----------------------------------------------------------------- the scoring
def _score_rows(rows, title):
    if not rows:
        print(f"{title}: no rows")
        return
    print(f"{title}: {len(rows)} picks\n")
    by = {}
    for r in rows:
        by.setdefault((r["family"], r["asset_class"]), []).append(r["net_pct"])
    print(f"{'family':12s} {'class':8s} {'n':>4s} {'WR':>6s} {'mean':>8s} {'PF':>6s} {'sd':>7s} {'t':>6s}")
    for (fam, klass), v in sorted(by.items()):
        n = len(v)
        wins = [x for x in v if x > 0]
        losses = [x for x in v if x <= 0]
        wr = len(wins) / n * 100
        mean = st.mean(v)
        sd = st.stdev(v) if n > 1 else 0.0
        t = mean / (sd / math.sqrt(n)) if sd else 0.0
        pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) != 0 else float("inf")
        print(f"{fam:12s} {klass:8s} {n:4d} {wr:5.1f}% {mean:+7.3f}% {pf:6.2f} {sd:6.3f}% {t:+6.2f}")
    allv = [r["net_pct"] for r in rows]
    print(f"\nALL: n={len(allv)} WR={sum(1 for x in allv if x>0)/len(allv)*100:.1f}% "
          f"mean={st.mean(allv):+.3f}%")


def mark_open(now):
    """Score the OPEN book at live marks. Not a result — these marks are
    unrealized, correlated and minutes old — but until the first TP/SL/time exit
    it is the only score the ledger can produce."""
    closed_ids = {r["pick_id"] for r in read_jsonl(RESOLVED)}
    prices, rows = {}, []
    for p in read_jsonl(PICKS):
        if p.get("closed") or p["pick_id"] in closed_ids:
            continue
        key = (p["symbol"], p["asset_class"])
        if key not in prices:
            prices[key] = live_price(*key)
        px = prices[key]
        if px is None:
            continue
        raw = (px / p["entry"] - 1.0) * (1 if p["side"] == "LONG" else -1)
        net = raw - COST_BP[p["asset_class"]] / 10000.0
        rows.append({**p, "mark": px, "net_pct": net * 100.0,
                     "hours": round((now - datetime.fromisoformat(p["opened_at"])).total_seconds() / 3600.0, 2)})
    return rows


# ------------------------------------------------------------------ scorecard
# The ledger is the honest record, but it is one JSONL line at a time. A
# scorecard turns it into what an operator actually needs: a dated snapshot with
# per-family/class verdicts, an equity curve and a drawdown, written to Git so
# the record survives a reboot, a lost session and a sceptical reader.
SCORECARD_JSON = LAB / "performance.json"
SCORECARD_HISTORY = LAB / "performance_history.jsonl"
SCORECARD_MD = LAB / "PERFORMANCE.md"
NOTIONAL = 10000.0          # comparability only; the lab sizes nothing
MIN_CLOSES = 30             # pre-registered: 30 closes before a family is judged
SNAPSHOT_GAP_S = 15 * 60    # never append the same ledger twice within 15 min


def _bucket_stats(vals):
    n = len(vals)
    if not n:
        return {"n": 0, "wins": 0, "wr": None, "mean": None, "sd": None,
                "t": None, "pf": None, "sum_pct": 0.0, "pnl": 0.0}
    wins = [x for x in vals if x > 0]
    losses = [x for x in vals if x <= 0]
    mean = st.mean(vals)
    sd = st.stdev(vals) if n > 1 else 0.0
    t = (mean / (sd / math.sqrt(n))) if sd else None
    pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) else None
    return {"n": n, "wins": len(wins), "wr": len(wins) / n * 100.0,
            "mean": mean, "sd": sd, "t": t, "pf": pf,
            "sum_pct": sum(vals), "pnl": sum(vals) / 100.0 * NOTIONAL}


def _verdict(s):
    """Pre-registered decision rule from the published plan.

    Under 30 closes there is no verdict, not a weak one -- that is the whole
    reason the lab exists. At 30+, a non-positive mean retires the family; a
    positive mean that is not yet significant is watched, not promoted.
    """
    if s["n"] < MIN_CLOSES:
        return "INSUFFICIENT"
    if s["mean"] <= 0:
        return "RETIRE"
    if s["t"] is not None and s["t"] >= 2.0:
        return "CANDIDATE"
    return "WATCH"


def _gate_for(vals_picks, klass, book):
    """What this bucket must show *before* it has data, from its own geometry.

    CANDIDATE needs mean net > 0 and t >= 2 at 30 closes. Both are computable in
    advance from the tp/sl the book booked:

      * break-even WR: WR*(tp+sl) = sl + cost  ->  WR = (sl+cost)/(tp+sl)
      * mean needed for t>=2: under a win/loss two-point model the sd is
        (tp+sl)*sqrt(WR*(1-WR)), so mean >= 2*sd/sqrt(30).

    Publishing the number now is the point: a bucket that cannot reach it is a
    known dead end, and a bucket that clears it is not a search for a favourable
    threshold after the fact.
    """
    geo = BOOKS[book]
    cost_pct = COST_BP[klass] / 100.0
    tp, sl = [], []
    for p in vals_picks:
        entry = p.get("entry") or 0
        if not entry or p.get("tp") is None or p.get("sl") is None:
            continue
        tp.append(abs(p["tp"] - entry) / entry * 100.0)
        sl.append(abs(p["sl"] - entry) / entry * 100.0)
    if tp:
        tp_pct, sl_pct = st.mean(tp), st.mean(sl)
    else:  # no picks yet: fall back to the book's ATR multiples, no ATR known
        tp_pct, sl_pct = float(geo["tp_atr"]), float(geo["sl_atr"])
    span = tp_pct + sl_pct
    req_wr = (sl_pct + cost_pct) / span * 100.0 if span else None
    sd_model = span * math.sqrt((req_wr / 100.0) * (1 - req_wr / 100.0)) if req_wr else None
    mean_for_t = 2.0 * sd_model / math.sqrt(MIN_CLOSES) if sd_model is not None else None
    return {
        "book": book,
        "tp_pct": round(tp_pct, 4),
        "sl_pct": round(sl_pct, 4),
        "cost_pct": round(cost_pct, 4),
        "breakeven_wr_pct": round(req_wr, 2) if req_wr is not None else None,
        "candidate_needs": {
            "min_closes": MIN_CLOSES,
            "wr_pct_above": round(req_wr, 2) if req_wr is not None else None,
            "mean_net_pct_above": 0.0,
            "mean_net_pct_for_t2": round(mean_for_t, 4) if mean_for_t is not None else None,
        },
        "band": "ACCEPT" if (req_wr is not None and req_wr < 55) else "LONG-SHOT",
        "note": ("break-even WR includes the round-trip cost; the t>=2 figure uses a "
                 "win/loss two-point sd model at exactly 30 closes"),
    }


def _eta_hours(closed_n, scheduled, rate, now, target=MIN_CLOSES):
    """Hours until `target` closes for one bucket, from the known exit schedule.

    Every pick has a guaranteed close at opened_at + its own hold, so the schedule
    is a lower bound on the clock: TP/SL can only pull closes forward. If the
    pending pipeline cannot supply the remaining closes, the tail is filled at the
    observed emission rate -- never silently assumed to be infinite.
    """
    need = target - closed_n
    if need <= 0:
        return 0.0
    ts = sorted(t for t in scheduled if t > now)
    if len(ts) >= need:
        return round((ts[need - 1] - now).total_seconds() / 3600.0, 2)
    base = ts[-1] if ts else now
    if not rate or rate <= 0:
        return None
    return round(max(0.0, (base - now).total_seconds() / 3600.0) + (need - len(ts)) / rate, 2)


def _drawdown(pnls):
    """Peak-to-trough on the cumulative P&L curve, in notional dollars."""
    cum = peak = worst = 0.0
    for p in pnls:
        cum += p
        peak = max(peak, cum)
        worst = min(worst, cum - peak)
    return cum, worst


def build_scorecard(now=None):
    now = now or datetime.now(timezone.utc)
    resolved = read_jsonl(RESOLVED)
    picks = read_jsonl(PICKS)
    closed_ids = {r.get("pick_id") for r in resolved}
    open_rows = [p for p in picks
                 if not p.get("closed") and p.get("pick_id") not in closed_ids]
    resolved = sorted(resolved, key=lambda r: r.get("closed_at") or "")

    by_fc, by_fam, by_cls, by_book = {}, {}, {}, {}
    for r in resolved:
        v = r.get("net_pct")
        if v is None:
            continue
        # Rows written before books existed were booked by g1: default to the
        # locked cohort, never to the live arm.
        book = r.get("book") or "g1"
        by_fc.setdefault((book, r["family"], r["asset_class"]), []).append(v)
        by_fam.setdefault(r["family"], []).append(v)
        by_cls.setdefault(r["asset_class"], []).append(v)
        by_book.setdefault(book, []).append(v)

    allv = [r["net_pct"] for r in resolved if r.get("net_pct") is not None]
    total, dd = _drawdown([v / 100.0 * NOTIONAL for v in allv])
    # The closed-book curve, in closure order. Kept in the snapshot so a reader can
    # see *when* the P&L was earned, not just the final sum -- a curve that only
    # exists as a total hides every drawdown that produced it.
    curve, run = [], 0.0
    for r in resolved:
        if r.get("net_pct") is None:
            continue
        run += r["net_pct"] / 100.0 * NOTIONAL
        curve.append({"closed_at": r.get("closed_at"), "pick_id": r.get("pick_id"),
                      "family": r.get("family"), "asset_class": r.get("asset_class"),
                      "net_pct": round(r["net_pct"], 4), "cum_pnl": round(run, 2)})
    reasons = {}
    for r in resolved:
        reasons[r.get("exit_reason", "?")] = reasons.get(r.get("exit_reason", "?"), 0) + 1

    # ---- pre-data gate: what each bucket's own geometry demands, plus the clock
    gate, eta = {}, {}
    by_bucket_picks = {}
    for p in picks:
        key = (p.get("book") or "g1", p["family"], p["asset_class"])
        by_bucket_picks.setdefault(key, []).append(p)
    # Throughput is picks per cron cycle, and the cron is hourly: a bucket that
    # emitted 2 picks across 4 cycles runs at 0.5 picks/h, not at "2 picks per
    # ten minutes" just because the newest cohort is young.
    book_cycles = {}
    for p in picks:
        bkey = p.get("book") or "g1"
        book_cycles.setdefault(bkey, set()).add(p.get("cycle") or p["opened_at"][:13])
    for (b, fam, klass), rows in sorted(by_bucket_picks.items()):
        k = f"{b}|{fam}|{klass}"
        gate[k] = _gate_for(rows, klass, b)
        already = by_fc.get((b, fam, klass), [])
        scheduled = []
        for p in rows:
            hold = p.get("max_hold_h") or MAX_HOLD_H[p["asset_class"]]
            scheduled.append(datetime.fromisoformat(p["opened_at"]) + timedelta(hours=hold))
        emit_rate = len(rows) / max(len(book_cycles.get(b, ())), 1)
        sched_24h = sum(1 for t in scheduled if now < t <= now + timedelta(hours=24))
        sched_rate = sched_24h / 24.0
        rate = max(emit_rate, sched_rate)
        e = {
            "closed": len(already),
            "pending": len(rows) - len(already),
            "scheduled_closes_next_24h": sched_24h,
            "emission_rate_per_h": round(emit_rate, 3),
            "cycles_in_book": max(len(book_cycles.get(b, ())), 1),
            "scheduled_rate_per_h": round(sched_rate, 3),
            "closes_per_h": round(rate, 3),
            # A book that is no longer emitting cannot grow its sample: filling the
            # tail at a historical rate would print a verdict date that never
            # arrives. Only the live book gets to extrapolate.
            "can_grow": b == ACTIVE_BOOK,
            "hours_to_gate": _eta_hours(len(already), scheduled,
                                        rate if b == ACTIVE_BOOK else 0.0, now),
            "basis": "guaranteed hold-limit schedule, so TP/SL can only bring it forward",
        }
        e["projected_gate_utc"] = (
            (now + timedelta(hours=e["hours_to_gate"])).strftime("%Y-%m-%dT%H:%MZ")
            if e["hours_to_gate"] is not None else None)
        eta[k] = e

    # ---- hold clock: did each book exit on the hold it actually booked?
    # A book that silently resolves on another book's hold, or that lets a pick
    # overrun its limit, is not the experiment it claims to be. This is checked
    # against the row's own max_hold_h, never the class default.
    hold_clock = {}
    for r in resolved:
        b = r.get("book") or "g1"
        hc = hold_clock.setdefault(b, {"closed": 0, "hours": [], "breaches": 0,
                                      "first_close_utc": None, "reasons": {}})
        hc["closed"] += 1
        hc["reasons"][r.get("exit_reason", "?")] = hc["reasons"].get(r.get("exit_reason", "?"), 0) + 1
        if hc["first_close_utc"] is None:
            hc["first_close_utc"] = r.get("closed_at")
        if r.get("hours") is not None:
            hrs = float(r["hours"])
            hc["hours"].append(hrs)
            limit = r.get("max_hold_h") or BOOKS.get(b, {}).get("hold_h") \
                or MAX_HOLD_H.get(r["asset_class"], 30.0)
            # 0.02 h = one bar of slack, so a bar-stamped time exit never reads as a breach
            if hrs > float(limit) + 0.02:
                hc["breaches"] += 1
    for b, hc in hold_clock.items():
        hc["hold_h"] = BOOKS.get(b, {}).get("hold_h")
        hc["mean_hours"] = round(st.mean(hc["hours"]), 2) if hc["hours"] else None
        hc["max_hours"] = round(max(hc["hours"]), 2) if hc["hours"] else None
        hc.pop("hours")

    cycles = sorted({p.get("cycle") for p in picks if p.get("cycle")})
    open_by_cls = {}
    for p in open_rows:
        open_by_cls[p["asset_class"]] = open_by_cls.get(p["asset_class"], 0) + 1
    oldest = None
    if open_rows:
        oldest = round(max((now - datetime.fromisoformat(p["opened_at"])).total_seconds()
                           for p in open_rows) / 3600.0, 2)

    def block(vals):
        s = _bucket_stats(vals)
        s["verdict"] = _verdict(s)
        return s

    return {
        "snapshot_utc": now.isoformat(),
        "notional_per_pick": NOTIONAL,
        "min_closes_for_verdict": MIN_CLOSES,
        "cycles": len(cycles),
        "first_cycle": cycles[0] if cycles else None,
        "last_cycle": cycles[-1] if cycles else None,
        "picks_total": len(picks),
        "open_total": len(open_rows),
        "resolved_total": len(resolved),
        "open_by_class": open_by_cls,
        "oldest_open_hours": oldest,
        "exit_mix": reasons,
        "overall": block(allv),
        "by_class": {k: block(v) for k, v in sorted(by_cls.items())},
        "by_family": {k: block(v) for k, v in sorted(by_fam.items())},
        "books": {k: {"tp_atr": b["tp_atr"], "sl_atr": b["sl_atr"],
                      "hold_h": b["hold_h"],
                      "breakeven_wr": round(b["sl_atr"] / (b["tp_atr"] + b["sl_atr"]) * 100.0, 2),
                      "active": k == ACTIVE_BOOK}
                  for k, b in BOOKS.items()},
        "by_book": {k: block(v) for k, v in sorted(by_book.items())},
        "by_family_class": {f"{b}|{f}|{c}": block(v)
                            for (b, f, c), v in sorted(by_fc.items())},
        "gate": gate,
        "time_to_verdict": eta,
        "hold_clock": hold_clock,
        "equity": {"cum_pnl": total, "max_drawdown": dd,
                   "return_on_notional": total / NOTIONAL * 100.0 if NOTIONAL else 0.0,
                   "curve": curve},
        "paper_only": True,
        "money_ready": False,
        "note": ("No result exists until picks close. Unrealized marks are not "
                 "results; open rows are counted, never scored."),
    }


def scorecard_markdown(card):
    def f(x, spec="+.3f", dash="--"):
        return dash if x is None else format(x, spec)

    L = []
    L.append(f"# Hourly paper lab — performance scorecard")
    L.append("")
    L.append(f"Snapshot `{card['snapshot_utc']}`  ·  paper only, no orders, no capital. "
             f"**money_ready: false**")
    L.append("")
    L.append(f"- Cycles emitted: **{card['cycles']}** "
             f"({card['first_cycle']} → {card['last_cycle']})")
    L.append(f"- Picks: **{card['picks_total']}** total · **{card['open_total']}** open · "
             f"**{card['resolved_total']}** closed")
    o = card["overall"]
    if not o["n"]:
        L.append("- **No closed pick yet — there is no measured result.** The open book "
                 "is marked to market on `notes/buffy-hourly-lab-marks`; those marks are "
                 "unrealized, correlated and minutes old, so they never change a rule.")
    else:
        L.append(f"- Closed book: n={o['n']} WR **{o['wr']:.1f}%** mean net "
                 f"**{o['mean']:+.3f}%** t={f(o['t'], '+.2f')} PF={f(o['pf'], '.2f')}")
        L.append(f"- Cumulative P&L on ${NOTIONAL:,.0f}/pick: **${card['equity']['cum_pnl']:+,.2f}** "
                 f"({card['equity']['return_on_notional']:+.2f}% of one unit) · "
                 f"max drawdown **${card['equity']['max_drawdown']:+,.2f}**")
        L.append(f"- Exit mix: " + (", ".join(f"{k} {v}" for k, v in sorted(card['exit_mix'].items()))
                                      or "--"))
    L.append("")
    L.append("## Family × class (the only buckets that may be judged)")
    L.append("")
    if card["by_family_class"]:
        L.append("| book | family | class | n | WR | mean net % | PF | t | verdict |")
        L.append("|---|---|---|---:|---:|---:|---:|---:|---|")
        for key, s in card["by_family_class"].items():
            book, fam, klass = key.split("|")
            L.append(f"| {book} | {fam} | {klass} | {s['n']} | "
                     f"{f(s['wr'], '.1f') if s['wr'] is not None else '--'} | "
                     f"{f(s['mean'])} | {f(s['pf'], '.2f')} | {f(s['t'], '+.2f')} | **{s['verdict']}** |")
    else:
        L.append("_empty — nothing has closed yet_")
    L.append("")
    L.append("## Gate before data — what each bucket must show to be CANDIDATE")
    L.append("")
    if card.get("gate"):
        L.append("| bucket | TP % | SL % | cost % | break-even WR | mean net % > | mean net % for t≥2 |")
        L.append("|---|---:|---:|---:|---:|---:|---:|")
        for key, g in card["gate"].items():
            c = g["candidate_needs"]
            L.append(f"| {key} | {g['tp_pct']:.2f} | {g['sl_pct']:.2f} | {g['cost_pct']:.2f} | "
                     f"**{f(g['breakeven_wr_pct'], '.1f')}%** | "
                     f"{f(c['mean_net_pct_above'], '.2f')} | {f(c['mean_net_pct_for_t2'], '+.3f')} |")
        L.append("")
        L.append("A bucket is CANDIDATE only when it clears *both* columns at 30+ closes: "
                 "mean net above 0 **and** t ≥ 2. The break-even WR already includes the "
                 "round-trip cost, so a hit rate below it cannot be a candidate however "
                 "many picks accumulate.")
    else:
        L.append("_empty — no picks yet_")
    L.append("")
    L.append("## Time to verdict")
    L.append("")
    if card.get("time_to_verdict"):
        L.append("| bucket | closed | pending | closes next 24 h | closes/h | hours to 30 closes |")
        L.append("|---|---:|---:|---:|---:|---:|")
        for key, e in card["time_to_verdict"].items():
            L.append(f"| {key} | {e['closed']} | {e['pending']} | {e['scheduled_closes_next_24h']} | "
                     f"{e['closes_per_h']:.2f} | "
                     f"{f(e['hours_to_gate'], '.1f') if e['hours_to_gate'] is not None else 'n/a'} |")
        L.append("")
        L.append("Closes/h is picks per cron cycle (the cron is hourly), or the guaranteed "
                 "hold-limit schedule if that is higher — whichever the bucket has actually "
                 "shown. Every pick is guaranteed out at its own hold limit, so TP/SL can "
                 "only shorten the wait; a bucket whose pending picks cannot reach 30 has its "
                 "tail filled at the emission rate, never assumed to be infinite.")
        L.append("")
        L.append("The projected gate is when the 30th close is expected, not a promise: a "
                 "bucket that stops emitting stops its own clock. Verdicts are re-evaluated "
                 "on every hourly tick, and each further 30 closes is a fresh verdict — the "
                 "last three verdicts per bucket are what matter, not the first one.")
        L.append("")
        L.append("`n/a` means the bucket's pending picks alone cannot reach 30 and its book "
                 "is no longer emitting, so no honest date exists. That is a stopped "
                 "experiment, not a slow one.")
    else:
        L.append("_empty — no picks yet_")
    L.append("")
    L.append("## Verdict timeline")
    L.append("")
    if card.get("time_to_verdict"):
        L.append("| bucket | closes | hours to 30 | projected gate | current verdict |")
        L.append("|---|---:|---:|---|---|")
        for key, e in card["time_to_verdict"].items():
            s = card["by_family_class"].get(key)
            L.append(f"| {key} | {e['closed']} | "
                     f"{f(e['hours_to_gate'], '.1f') if e['hours_to_gate'] is not None else 'n/a'} | "
                     f"{e['projected_gate_utc'] or 'n/a'} | {s['verdict'] if s else 'INSUFFICIENT'} |")
    else:
        L.append("_empty — no picks yet_")
    L.append("")
    L.append("## Hold clock — did each book exit on its own hold?")
    L.append("")
    if card.get("hold_clock"):
        L.append("| book | booked hold | closes | mean h held | max h held | overruns | exits |")
        L.append("|---|---:|---:|---:|---:|---:|---|")
        for b, hc in card["hold_clock"].items():
            L.append(f"| {b} | {hc['hold_h'] if hc['hold_h'] is not None else '--'} h | "
                     f"{hc['closed']} | {f(hc['mean_hours'], '.2f')} | {f(hc['max_hours'], '.2f')} | "
                     f"{hc['breaches']} | " +
                     (", ".join(f"{k} {v}" for k, v in sorted(hc['reasons'].items())) or "--") + " |")
        L.append("")
        L.append("An **overrun** is a close that came later than that row's own `max_hold_h` "
                 "(with one bar of slack). TP/SL exits are expected to be *shorter* than the "
                 "hold, which is why the hold is a ceiling and not a target.")
        L.append("")
        L.append("A hold that expires while an EQUITY market is closed cannot be filled until "
                 "the next bar, so equity rows booked in the last hours of the session "
                 "legitimately overrun — the clock is hourly, the tape is not. Crypto and "
                 "FX run through the hole; only equity shows that artefact.")
    else:
        L.append("_empty — no picks yet_")
    L.append("")
    L.append("## Books under test")
    L.append("")
    L.append("| book | geometry | hold | break-even WR | n | mean net % | verdict |")
    L.append("|---|---|---:|---:|---:|---:|---|")
    for name, g in card["books"].items():
        s = card["by_book"].get(name)
        L.append(f"| {name}{' (active)' if g['active'] else ''} | "
                 f"TP {g['tp_atr']:g}×ATR / SL {g['sl_atr']:g}×ATR | {g['hold_h']:g} h | "
                 f"{g['breakeven_wr']:.1f}% | {s['n'] if s else 0} | "
                 f"{f(s['mean']) if s else '--'} | {s['verdict'] if s else 'INSUFFICIENT'} |")
    L.append("")
    L.append("## Pooled by family and by class")
    L.append("")
    L.append("| slice | n | WR | mean net % | PF | verdict |")
    L.append("|---|---:|---:|---:|---:|---|")
    for name, s in card["by_family"].items():
        L.append(f"| family:{name} | {s['n']} | {f(s['wr'], '.1f') if s['wr'] is not None else '--'} | "
                 f"{f(s['mean'])} | {f(s['pf'], '.2f')} | {s['verdict']} |")
    for name, s in card["by_class"].items():
        L.append(f"| class:{name} | {s['n']} | {f(s['wr'], '.1f') if s['wr'] is not None else '--'} | "
                 f"{f(s['mean'])} | {f(s['pf'], '.2f')} | {s['verdict']} |")
    L.append("")
    L.append("## Open book")
    L.append("")
    L.append(f"- Open picks: **{card['open_total']}** " +
             (", ".join(f"{k} {v}" for k, v in sorted(card["open_by_class"].items())) or "--"))
    L.append(f"- Oldest open pick: **{card['oldest_open_hours'] if card['oldest_open_hours'] is not None else '--'} h** "
             "(each book exits on its own hold limit, so time exits start at "
             "first cohort + that book's hold)")
    L.append("")
    L.append("## How to read this")
    L.append("")
    L.append("- **INSUFFICIENT** below 30 closes is not a soft verdict: it is the refusal to "
             "call a coin-flip edge. Picks are correlated (same symbols, same hours), so the "
             "effective sample is smaller than n.")
    L.append("- **RETIRE** at 30+ closes with mean net ≤ 0 is pre-committed: kill the family, "
             "log the kill in `reports/hypothesis_registry.json`, stop paying its costs.")
    L.append("- **CANDIDATE** needs mean > 0 *and* t ≥ 2; even then it is a paper claim, not a "
             "promotion, and never capital.")
    for name, g in card["books"].items():
        L.append(f"- **{name}** breaks even at a **{g['breakeven_wr']:.1f}%** win rate before "
                 f"costs (TP {g['tp_atr']:g}×ATR / SL {g['sl_atr']:g}×ATR): a 55% hit rate "
                 + ("cannot clear it, so that book tests its own break-even rather than "
                    "the signal." if g["breakeven_wr"] > 55 else
                    "clears it, so that book can show the signal."))
    L.append("")
    L.append(f"Provenance: `reports/hourly_edge_lab/{{picks,resolved}}.jsonl` → "
             f"`performance.json` (this snapshot) → `performance_history.jsonl` (every snapshot).")
    return "\n".join(L)


def scorecard(quiet=False):
    ensure_dirs()
    card = build_scorecard()
    SCORECARD_JSON.write_text(json.dumps(card, indent=2))
    SCORECARD_MD.write_text(scorecard_markdown(card))

    # One history row per distinct ledger state, not one per invocation: a manual
    # rerun ten minutes after the cron tick must not double-count the same book.
    hist = read_jsonl(SCORECARD_HISTORY)
    last = hist[-1] if hist else None
    fresh = True
    if last and last.get("resolved_total") == card["resolved_total"] \
            and last.get("picks_total") == card["picks_total"] \
            and last.get("snapshot_utc"):
        age = (datetime.now(timezone.utc)
               - datetime.fromisoformat(last["snapshot_utc"])).total_seconds()
        fresh = age >= SNAPSHOT_GAP_S
    if fresh:
        append_jsonl(SCORECARD_HISTORY, {
            "snapshot_utc": card["snapshot_utc"],
            "picks_total": card["picks_total"],
            "open_total": card["open_total"],
            "resolved_total": card["resolved_total"],
            "n_scored": card["overall"]["n"],
            "mean_net_pct": card["overall"]["mean"],
            "wr": card["overall"]["wr"],
            "cum_pnl": card["equity"]["cum_pnl"],
            "max_drawdown": card["equity"]["max_drawdown"],
        })

    if not quiet:
        o = card["overall"]
        print(f"scorecard {card['snapshot_utc']}: {card['picks_total']} picks, "
              f"{card['open_total']} open, {card['resolved_total']} closed")
        if o["n"]:
            print(f"  overall n={o['n']} WR={o['wr']:.1f}% mean={o['mean']:+.3f}% "
                  f"cum=${card['equity']['cum_pnl']:+,.2f} dd=${card['equity']['max_drawdown']:+,.2f}")
        else:
            print("  no closed picks yet -- snapshot written, no verdict possible")
        for key, s in card["by_family_class"].items():
            print(f"  {key:26s} n={s['n']:<3d} verdict={s['verdict']}")
        for key, g in card["gate"].items():
            c = g["candidate_needs"]
            print(f"  gate {key:24s} needs WR > {g['breakeven_wr_pct']:.1f}% "
                  f"and mean net > {c['mean_net_pct_above']:.2f}% "
                  f"(t>=2 ~ {c['mean_net_pct_for_t2']:+.3f}%)")
        for key, e in card["time_to_verdict"].items():
            eta = "n/a" if e["hours_to_gate"] is None else f"{e['hours_to_gate']:.1f} h"
            print(f"  clock {key:23s} closed={e['closed']:<3d} pending={e['pending']:<3d} "
                  f"{e['closes_per_h']:.2f}/h -> 30 closes in {eta}")
        # One line per book so cron.log answers "did it exit on its own clock?"
        # without anyone having to open PERFORMANCE.md.
        for b, hc in card["hold_clock"].items():
            limit = "--" if hc["hold_h"] is None else f"{hc['hold_h']:g} h"
            print(f"  hold {b:23s} closes={hc['closed']:<3d} mean={hc['mean_hours']} h "
                  f"max={hc['max_hours']} h limit={limit} overruns={hc['breaches']} "
                  f"({'/'.join(f'{k} {v}' for k, v in sorted(hc['reasons'].items())) or '--'})")
        print(f"  wrote {SCORECARD_MD.relative_to(REPO)} and {SCORECARD_JSON.relative_to(REPO)}"
              f"{' (history appended)' if fresh else ' (history unchanged: same book)'}")
    return card


def report():
    rows = read_jsonl(RESOLVED)
    if not rows:
        print("no resolved picks yet — the lab needs at least one closed cycle")
        return
    _score_rows(rows, "resolved")
    fams = {r["family"] for r in rows}
    print(f"\nfamilies observed: {sorted(fams)}")
    print("(an edge needs |t| > 2 over dozens of independent picks, not a single session)")


def self_test():
    """Prove the math runs without touching the network."""
    bars = [{"t": i, "o": 100 + i * 0.1, "h": 100.5 + i * 0.1,
             "l": 99.5 + i * 0.1, "c": 100.2 + i * 0.1, "v": 1e6} for i in range(200)]
    s, d = sig_technical(bars)
    print(f"technical score {s:+.3f} {d}")
    s2, d2 = sig_pattern(bars)
    print(f"pattern   score {s2:+.3f} {d2}")
    assert -1 <= s <= 1 and -1 <= s2 <= 1
    print("open classes now:", sorted(open_classes()))
    print("self-test OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycle", action="store_true", help="run one pick+resolve cycle")
    ap.add_argument("--report", action="store_true", help="score the ledger")
    ap.add_argument("--resolve", action="store_true",
                    help="close matured TP/SL/time picks only, emit nothing")
    ap.add_argument("--mark", action="store_true",
                    help="mark the open book to market (unrealized, not a score)")
    ap.add_argument("--scorecard", action="store_true",
                    help="persist a dated performance snapshot (performance.json/.md) "
                         "and append it to performance_history.jsonl")
    ap.add_argument("--rebuild-resolved", action="store_true",
                    help="re-derive every closed pick from 1-minute bars and rewrite "
                         "resolved.jsonl (after changing the resolver)")
    ap.add_argument("--self-test", action="store_true", help="offline sanity check")
    ap.add_argument("--force", action="store_true", help="run even if a cycle ran <50 min ago")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return 0
    # Scoring without emitting: resolve_open() lives inside --cycle, so --report
    # alone never closes anything. With 50-min cycles + 30h holds that meant the
    # ledger stayed at 0 resolved rows forever unless new picks were also emitted.
    if args.mark:
        ensure_dirs()
        now = datetime.now(timezone.utc)
        rows = mark_open(now)
        _score_rows(rows, f"OPEN book marked {now.strftime('%Y-%m-%dT%H:%MZ')} (unrealized)")
        print("\n(unrealized, correlated, minutes old — this is not a result; only closed picks score)")
        return 0
    if args.scorecard:
        scorecard()
        return 0
    if args.rebuild_resolved:
        ensure_dirs()
        rebuild_resolved(datetime.now(timezone.utc))
        scorecard()
        return 0
    if args.resolve:
        ensure_dirs()
        closed = resolve_open(datetime.now(timezone.utc))
        print(f"closed {closed} picks")
        report()
        if closed:
            scorecard()
        return 0
    if args.report:
        report()
        return 0

    ensure_dirs()
    now = datetime.now(timezone.utc)
    # Guard: a manual run 10 minutes after the cron tick would emit near-duplicate
    # picks on the same symbols and inflate the sample with correlated rows.
    if not args.force:
        recent = [p for p in read_jsonl(PICKS)
                  if (now - datetime.fromisoformat(p["opened_at"])).total_seconds() < 50 * 60]
        if recent:
            last = max(datetime.fromisoformat(p["opened_at"]) for p in recent)
            print(f"a cycle already ran at {last.isoformat()} (<50 min ago) — use --force to override")
            report()
            return 0
    closed = resolve_open(now)
    emitted = emit_cycle(now)
    print(f"\nclosed {closed} picks, emitted {emitted} new")
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
