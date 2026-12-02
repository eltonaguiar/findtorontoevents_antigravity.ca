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
  --self-test run with synthetic data, no network

Deliberately NOT wired to smart_picks_engine or check_active_picks.
"""
from __future__ import annotations

import argparse
import json
import math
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
# Family-defined holding limit, in hours, before a time exit.
MAX_HOLD_H = {"EQUITY": 30.0, "CRYPTO": 30.0, "FOREX": 30.0}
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
def _binance_klines(symbol, interval="1h", limit=300):
    import requests
    last = None
    for host in ("https://api.binance.com", "https://data-api.binance.vision"):
        try:
            r = requests.get(f"{host}/api/v3/klines",
                             params={"symbol": symbol, "interval": interval, "limit": limit},
                             timeout=15)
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


def resolve_open(now):
    """Close any pick that hit TP/SL or exceeded its holding window."""
    open_picks = [p for p in read_jsonl(PICKS) if not p.get("closed")]
    closed_ids = {r["pick_id"] for r in read_jsonl(RESOLVED)}
    prices = {}
    n_closed = 0
    for p in open_picks:
        if p["pick_id"] in closed_ids:
            continue
        key = (p["symbol"], p["asset_class"])
        if key not in prices:
            prices[key] = live_price(*key)
        px = prices[key]
        if px is None:
            continue
        side = p["side"]
        raw = (px / p["entry"] - 1.0) * (1 if side == "LONG" else -1)
        cost = COST_BP[p["asset_class"]] / 10000.0
        net = raw - cost
        opened = datetime.fromisoformat(p["opened_at"])
        age_h = (now - opened).total_seconds() / 3600.0
        hit_tp = (px >= p["tp"]) if side == "LONG" else (px <= p["tp"])
        hit_sl = (px <= p["sl"]) if side == "LONG" else (px >= p["sl"])
        reason = "TP" if hit_tp else ("SL" if hit_sl else None)
        if reason is None and age_h >= MAX_HOLD_H[p["asset_class"]]:
            reason = "TIME"
        if reason is None:
            continue
        row = dict(p)
        row.update({"closed": True, "closed_at": now.isoformat(), "exit": px,
                    "exit_reason": reason, "gross_pct": raw * 100.0,
                    "net_pct": net * 100.0, "hours": round(age_h, 2),
                    "hit_tp": hit_tp, "hit_sl": hit_sl})
        append_jsonl(RESOLVED, row)
        n_closed += 1
    return n_closed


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
    for bet in collapse_candidates(candidates):
        side = bet["side"]
        px, a = bet["entry"], bet["atr"]
        tp = px + a * (1.0 if side == "LONG" else -1.0)
        sl = px - a * 2.0 * (1.0 if side == "LONG" else -1.0)
        row = {
            "pick_id": f"{cycle_id}-net-{bet['symbol']}",
            "cycle": cycle_id, "opened_at": now.isoformat(),
            "asset_class": bet["asset_class"], "family": bet["family"],
            "families": bet["families"], "family_scores": bet["family_scores"],
            "arms": bet["arms"], "agreeing_arms": bet["agreeing_arms"],
            "symbol": bet["symbol"], "side": side,
            "entry": px, "tp": tp, "sl": sl, "atr": a,
            "score": bet["score"], "cost_bp": COST_BP[bet["asset_class"]],
            "max_hold_h": MAX_HOLD_H[bet["asset_class"]], "detail": bet["detail"],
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
    if args.resolve:
        ensure_dirs()
        closed = resolve_open(datetime.now(timezone.utc))
        print(f"closed {closed} picks")
        report()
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
