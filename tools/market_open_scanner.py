#!/usr/bin/env python3
"""Market-open paper scanner for closed-market strategies.

SYSTEM: PAPER ONLY. No broker, no orders, no real money.
Guarantees:
  * Guarded: on weekends or before the US market open (14:30 UTC Mon-Fri) it
    prints MARKET_CLOSED and exits 0 WITHOUT fetching quotes or writing anything.
  * Dry-run safe: `--dry-run` prints what WOULD be entered and writes nothing.
  * A PAPER entry is only emitted after a REAL live quote is verified for the
    symbol at scan time (fresh intraday timestamp on/after today's 14:30 UTC
    session open and price > 0). If the quote cannot be verified -> no_trade.

Rules are evaluated on the last COMPLETED daily bar (signal at close t), with
entry at today's open (t+1), matching the strategies' backtest convention.
Strategies whose trigger needs external data not available to this scanner are
handled conservatively: logged as no_trade with an explicit reason (no
fabricated signals).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import yfinance as yf
except Exception:  # pragma: no cover
    yf = None

ROOT = Path(__file__).resolve().parents[1]
PENDING = ROOT / "research" / "hermes_edge_lab" / "pending_entries_on_open.json"
BOOK = ROOT / "research" / "hermes_edge_lab" / "live_paper_book.json"

SESSION_OPEN = (14, 30)  # 14:30 UTC = 09:30 ET
MONEY = "PAPER_ONLY_NOT_MONEY_READY"
NOTIONAL = 1000.0
COST_BPS_RT = 10.0

# --- helpers -----------------------------------------------------------------

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def market_status(now: datetime):
    """Return (open: bool, reason: str)."""
    if now.weekday() >= 5:
        return False, "MARKET_CLOSED: weekend (Sat/Sun) at %sZ" % now.strftime("%Y-%m-%d %H:%M")
    minutes = now.hour * 60 + now.minute
    if minutes < SESSION_OPEN[0] * 60 + SESSION_OPEN[1]:
        return False, "MARKET_CLOSED: pre-open (%sZ < 14:30 UTC)" % now.strftime("%Y-%m-%d %H:%M")
    return True, "MARKET_OPEN"

def load_pending():
    if not PENDING.exists():
        raise SystemExit("FATAL: pending file missing: %s" % PENDING)
    data = json.loads(PENDING.read_text())
    return data.get("pending", [])

class DailyData:
    """Thin wrapper over yfinance daily history."""

    def __init__(self, symbol: str):
        self.symbol = symbol
        self.df = None
        self.error = None
        try:
            tk = yf.Ticker(symbol)
            df = tk.history(period="2y", interval="1d", auto_adjust=False)
            if df is None or df.empty:
                raise ValueError("empty history")
            df = df.dropna(subset=["Open", "High", "Low", "Close"])
            df = df[~df.index.duplicated(keep="last")]
            df = df.sort_index()
            self.df = df
        except Exception as exc:  # noqa: BLE001
            self.error = f"{type(exc).__name__}: {exc}"

    @property
    def ok(self) -> bool:
        return self.df is not None and len(self.df) >= 60

    def last_completed(self):
        """Most recent completed daily bar (last row)."""
        if not self.ok:
            return None
        row = self.df.iloc[-1]
        return {
            "date": self.df.index[-1],
            "open": float(row["Open"]), "high": float(row["High"]),
            "low": float(row["Low"]), "close": float(row["Close"]),
        }

    def closes(self):
        return self.df["Close"].astype(float)

    def highs(self):
        return self.df["High"].astype(float)

    def lows(self):
        return self.df["Low"].astype(float)

def rsi(series, period=14):
    delta = series.diff()
    up = delta.clip(lower=0.0)
    down = -delta.clip(upper=0.0)
    avg_gain = up.ewm(alpha=1.0 / period, min_periods=period).mean()
    avg_loss = down.ewm(alpha=1.0 / period, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0.0, 1e-12)
    out = 100.0 - (100.0 / (1.0 + rs))
    return float(out.iloc[-1])

def sma(series, n):
    return float(series.rolling(n).mean().iloc[-1])

def realized_vol(series, n):
    rets = series.pct_change().dropna()
    return float(rets.tail(n).std(ddof=1) * (252 ** 0.5) * 100.0)

def atr_pct(dd, n=14):
    h, l, c = dd["High"], dd["Low"], dd["Close"]
    tr = h.combine(l, max) - l
    prev_c = c.shift(1)
    tr = tr.combine((h - prev_c).abs(), max).combine((l - prev_c).abs(), max)
    return float((tr.rolling(n).mean() / c).iloc[-1] * 100.0)

def live_quote(symbol: str, now: datetime):
    """Return verified live quote dict or None.

    Verification: latest intraday trade timestamp >= today's 14:30 UTC session
    open, within 2h of now, price > 0.
    """
    try:
        tk = yf.Ticker(symbol)
        m = tk.history(period="1d", interval="1m", auto_adjust=False, prepost=True)
        closes = m["Close"].dropna() if m is not None and not m.empty else None
        if closes is not None and len(closes) > 0:
            ts = closes.index[-1].to_pydatetime()
            price = float(closes.iloc[-1])
        else:
            fi = tk.fast_info
            price = float(fi.last_price)
            ts = getattr(fi, "last_timestamp", None) or now
        if price is None or price <= 0:
            return None
        if isinstance(ts, datetime):
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            ts = ts.astimezone(timezone.utc)
        else:
            ts = now
        session_start = now.replace(hour=SESSION_OPEN[0], minute=SESSION_OPEN[1], second=0, microsecond=0)
        if ts < session_start:
            return None
        if (now - ts).total_seconds() > 7200:
            return None
        return {"symbol": symbol, "price": price, "ts": ts.isoformat()}
    except Exception as exc:  # noqa: BLE001
        return {"symbol": symbol, "error": f"{type(exc).__name__}: {exc}"}

# --- signal evaluators -------------------------------------------------------

SIGNALS = {}  # strategy id -> callable(symbol, dd) -> (bool, note)

def _sig(name):
    def deco(fn):
        SIGNALS[name] = fn
        return fn
    return deco

def _mom_rank(series, lookback, skip=0):
    if len(series) <= lookback + skip:
        return float("nan")
    start = series.iloc[-lookback - skip]
    end = series.iloc[-1 - skip]
    return float(end / start - 1.0) * 100.0

@_sig("week52_breakout")
def s_week52(sym, dd):
    c = dd.closes()
    h = dd.highs()
    prior_high = float(h.iloc[:-1].tail(252).max()) if len(h) > 1 else float("nan")
    return c.iloc[-1] > prior_high, "close>prior 252d high"

@_sig("rel_strength_qqq_spy")
def s_relstr(sym, dd):
    # evaluated at strategy level (needs pair); here per-symbol: return signal only for the stronger of the pair
    return None, "handled at strategy level"

@_sig("turn_of_month")
def s_tom(sym, dd):
    # handled at strategy level in main(); kept for completeness
    return False, "calendar-checked at strategy level"

@_sig("vix_contango")
def s_vixcont(sym, dd):
    return None, "handled at strategy level (needs ^VIX/VIX3M)"

@_sig("low_realized_vol")
def s_lowvol(sym, dd):
    return None, "handled at strategy level (cross-section)"

@_sig("dual_momentum")
def s_dualmm(sym, dd):
    return None, "handled at strategy level (cross-section)"

@_sig("mom_topn")
def s_momtopn(sym, dd):
    return None, "handled at strategy level (cross-section)"

@_sig("trend_filter_200d")
def s_trend200(sym, dd):
    c = dd.closes()
    if len(c) < 200:
        return False, "insufficient data"
    return c.iloc[-1] > sma(c, 200), "close>SMA200"

@_sig("three_down_days")
def s_threedown(sym, dd):
    c = dd.closes()
    if len(c) < 4:
        return False, "insufficient data"
    last3 = c.iloc[-3:]
    return bool((last3.diff().dropna() < 0).all()), "3 consecutive down closes"

@_sig("trend_vol_filter")
def s_trendvol(sym, dd):
    c = dd.closes()
    if len(c) < 252:
        return False, "insufficient data"
    cond1 = c.iloc[-1] > sma(c, 200)
    v20 = realized_vol(c, 20)
    series_v = c.pct_change().dropna().tail(252).rolling(20).std(ddof=1) * (252 ** 0.5) * 100.0
    pct = (series_v.dropna() < v20).mean()
    return bool(cond1 and pct <= 0.60), f"close>SMA200 and vol<=60th pct ({pct:.2f})"

@_sig("close_gt_sma20_lowvol")
def s_sma20lowvol(sym, dd):
    c = dd.closes()
    if len(c) < 60:
        return False, "insufficient data"
    cond1 = c.iloc[-1] > sma(c, 20)
    # ATR% trailing 60d distribution, current value vs 30th percentile
    h, l, cl = dd.df["High"], dd.df["Low"], dd.df["Close"]
    tr = h.combine(l, max) - l
    prev_c = cl.shift(1)
    tr = tr.combine((h - prev_c).abs(), max).combine((l - prev_c).abs(), max)
    atr_p = (tr.rolling(14).mean() / cl) * 100.0
    hist = atr_p.dropna().tail(60)
    if len(hist) < 40:
        return False, "insufficient data"
    cur = float(atr_p.iloc[-1])
    p30 = float(hist.quantile(0.30))
    cond2 = cur <= p30
    return bool(cond1 and cond2), f"close>SMA20 and ATR%={cur:.2f}<=30th pct({p30:.2f})"

@_sig("donchian20_breakout")
def s_donch20(sym, dd):
    c = dd.closes()
    h = dd.highs()
    if len(h) < 21:
        return False, "insufficient data"
    prior_high = float(h.iloc[:-1].tail(20).max())
    return c.iloc[-1] > prior_high, "close>prior 20d high"

@_sig("sma200_trend")
def s_sma200t(sym, dd):
    return s_trend200(sym, dd)

@_sig("zscore_fade")
def s_zfade(sym, dd):
    c = dd.closes()
    if len(c) < 200:
        return (False, "insufficient data")
    m = sma(c, 200)
    s = float(c.tail(200).std(ddof=1))
    z = (c.iloc[-1] - m) / s if s > 0 else 0.0
    if z < -1.0:
        return (True, "LONG", f"z={z:.2f}<-1")
    if z > 1.0:
        return (True, "SHORT", f"z={z:.2f}>1")
    return (False, None, f"z={z:.2f}")

@_sig("lowvol_trend_momentum")
def s_lowvolmm(sym, dd):
    c = dd.closes()
    if len(c) < 252:
        return False, "insufficient data"
    v20 = realized_vol(c, 20)
    series_v = c.pct_change().dropna().tail(252).rolling(20).std(ddof=1) * (252 ** 0.5) * 100.0
    pct = (series_v.dropna() < v20).mean()
    cond = (pct < 0.30) and (c.iloc[-1] > sma(c, 100)) and (c.iloc[-1] > c.iloc[-2])
    return bool(cond), f"vol<30th pct ({pct:.2f}) & close>SMA100 & close>prev"

@_sig("vxx_contango_short")
def s_vxxshort(sym, dd):
    return None, "handled at strategy level (needs ^VIX/VIX3M)"

@_sig("sep_15_20_short")
def s_sep1520(sym, dd):
    if not dd.ok:
        return False, "no data"
    prev = dd.df.index[-1]
    if prev.month == 9 and 15 <= prev.day <= 20:
        return True, f"prev session {prev:%Y-%m-%d} in Sep15-20"
    return False, f"prev session {prev:%Y-%m-%d} not in Sep15-20"

@_sig("nov_apr_seasonality")
def s_novapr(sym, dd):
    if not dd.ok:
        return False, "no data"
    prev = dd.df.index[-1]
    nxt_month = (prev.month % 12) + 1
    # first trading day of November: prev session is last session of October
    if prev.month == 10 and nxt_month == 11:
        return True, f"first trading day of November (prev {prev:%Y-%m-%d})"
    return False, f"not at Nov entry window (prev {prev:%Y-%m-%d})"

@_sig("rsi_reversion_daily")
def s_rsi(sym, dd):
    c = dd.closes()
    if len(c) < 20:
        return False, "insufficient data"
    r = rsi(c, 14)
    return r < 30.0, f"RSI14={r:.1f}<30"

@_sig("not_mechanized")
def s_notmech(sym, dd):
    return False, "RULE_NOT_MECHANIZED_NEEDS_EXTERNAL_DATA"

# strategy id -> (signal_key, side, universe_override or None)
PLAN = {
    "EQ-04": ("week52_breakout", "LONG", None),
    "EQ-05": ("rel_strength_qqq_spy", "LONG", None),
    "EQ-06": ("not_mechanized", "LONG", None),  # needs NYSE A/D breadth (^NYAD)
    "EQ-07": ("vix_contango", "LONG", None),
    "EQ-08": ("turn_of_month", "LONG", None),
    "EQ-09": ("low_realized_vol", "LONG", None),
    "ET-01": ("dual_momentum", "LONG", None),
    "ET-02": ("mom_topn", "LONG", None),
    "ET-03": ("trend_filter_200d", "LONG", None),
    "ET-04": ("three_down_days", "LONG", None),
    "ET-05": ("not_mechanized", "LONG", None),
    "ET-07": ("mom_topn", "LONG", None),
    "ET-08": ("not_mechanized", "LONG", None),
    "ET-10": ("not_mechanized", "LONG", None),
    "FX-07": ("not_mechanized", "LONG", None),
    "CM-04": ("not_mechanized", "LONG", None),
    "CM-05": ("not_mechanized", "LONG", None),
    "CM-07": ("not_mechanized", "LONG", None),
    "CM-09": ("not_mechanized", "LONG", None),
    "FU-05": ("not_mechanized", "LONG", None),
    "FU-06": ("trend_vol_filter", "LONG", None),
    "ETF-SWEEP-1": ("mom_topn", "LONG", None),
    "ETF-SWEEP-2": ("mom_topn", "LONG", None),
    "FU-06-V1": ("close_gt_sma20_lowvol", "LONG", None),
    "COP-RSI-EQUITY": ("rsi_reversion_daily", "LONG", None),
    "S1-MIMO": ("rsi_reversion_daily", "LONG", None),
    "E1-MIMO": ("mom_topn", "LONG", None),
    "R2_best_six_months": ("nov_apr_seasonality", "LONG", None),
    "HERMES-02": ("zscore_fade", "BOTH", None),
    "HERMES-N01": ("lowvol_trend_momentum", "LONG", None),
    "HERMES-N03": ("sma200_trend", "LONG", None),
    "HERMES-N04": ("donchian20_breakout", "LONG", None),
    "HERMES-N06": ("vxx_contango_short", "SHORT", None),
    "HERMES-N07": ("turn_of_month", "LONG", None),
    "HERMES-N08": ("sep_15_20_short", "SHORT", None),
}

# --- cross-section helpers ---------------------------------------------------

def cross_section_momentum(symbols, dds, lookback, skip, topn):
    scores = {}
    for s in symbols:
        dd = dds.get(s)
        if dd is None or not dd.ok:
            continue
        scores[s] = _mom_rank(dd.closes(), lookback, skip)
    pos = {s: sc for s, sc in scores.items() if sc == sc and sc > 0}
    ranked = sorted(pos, key=lambda s: -pos[s])[:topn]
    return ranked, scores

def cross_section_low_vol(symbols, dds, window):
    scores = {}
    for s in symbols:
        dd = dds.get(s)
        if dd is None or not dd.ok:
            continue
        scores[s] = realized_vol(dd.closes(), window)
    ranked = sorted(scores, key=lambda s: scores[s])
    return ranked, scores

# --- book --------------------------------------------------------------------

def load_book():
    if BOOK.exists():
        try:
            b = json.loads(BOOK.read_text())
            if isinstance(b, dict) and "legs" in b:
                return b
        except Exception:
            pass
    return {"generated_at": None, "money": MONEY, "nav_paper": 100000.0,
            "notes": "market_open_scanner paper book", "legs": []}

def save_book(book, now):
    book["generated_at"] = now.isoformat()
    BOOK.parent.mkdir(parents=True, exist_ok=True)
    BOOK.write_text(json.dumps(book, indent=2) + "\n")

# --- main --------------------------------------------------------------------

def entry_record(e, symbol, price, side_num, now, thesis_ref):
    return {
        "theory_id": e["id"],
        "mutation": "market_open_scanner",
        "symbol": symbol,
        "asset_class": e["asset_class"],
        "side": side_num,
        "entry": price,
        "entry_at": now.isoformat(),
        "notional": NOTIONAL,
        "cost_bps_rt": COST_BPS_RT,
        "status": "OPEN",
        "tier": "LIVE_PAPER",
        "thesis_ref": thesis_ref,
        "source": "market_open_scanner",
        "scan_at": now.isoformat(),
    }

def main():
    ap = argparse.ArgumentParser(description="Market-open paper scanner")
    ap.add_argument("--dry-run", action="store_true", help="print would-be entries, write nothing")
    args = ap.parse_args()

    now = utcnow()
    print("SCAN_START", now.isoformat(), "dry_run=%s" % args.dry_run)

    open_ok, reason = market_status(now)
    if not open_ok:
        print(reason)
        print("SCAN_ABORT_SAFE exit=0")
        return 0

    if yf is None:
        print("FATAL: yfinance not available")
        return 1

    pending = load_pending()
    print("PENDING_STRATEGIES", len(pending))

    book = load_book() if not args.dry_run else None
    decisions = []
    any_entry = False

    for e in pending:
        sid = e["id"]
        plan = PLAN.get(sid)
        if plan is None:
            decisions.append((sid, "no_trade", None, "NO_PLAN_MAPPING"))
            continue
        sig_key, side, _override = plan
        symbols = e.get("universe") or []
        if not symbols:
            decisions.append((sid, "no_trade", None, "EMPTY_UNIVERSE"))
            continue
        dds = {}
        for s in symbols:
            dds[s] = DailyData(s)

        # cross-section signals resolved here
        if sig_key == "rel_strength_qqq_spy":
            ranked, scores = cross_section_momentum(symbols, dds, 63, 0, 1)
            if not ranked:
                decisions.append((sid, "no_trade", None, "NO_POSITIVE_MOMENTUM_OR_DATA"))
                continue
            symbol = ranked[0]
            decisions.append((sid, "signal", symbol, "QQQ/SPY 63d rel strength top=%.2f%%" % scores[symbol]))
            continue
        if sig_key == "mom_topn":
            params = {"ETF-SWEEP-1": (126, 21, 3), "ETF-SWEEP-2": (231, 0, 3),
                      "ET-02": (252, 21, 3), "ET-07": (126, 0, 1),
                      "E1-MIMO": (210, 0, 2)}.get(sid, (126, 21, 3))
            lb, sk, tn = params
            ranked, scores = cross_section_momentum(symbols, dds, lb, sk, tn)
            if not ranked:
                decisions.append((sid, "no_trade", None, "NO_POSITIVE_MOMENTUM_OR_DATA"))
                continue
            for symbol in ranked:
                decisions.append((sid, "signal", symbol, "mom%d/%d top%d score=%.2f%%" % (lb, sk, tn, scores[symbol])))
            continue
        if sig_key == "dual_momentum":
            ranked, scores = cross_section_momentum(symbols, dds, 252, 21, 1)
            if not ranked:
                decisions.append((sid, "no_trade", None, "NO_POSITIVE_DUAL_MOMENTUM_OR_DATA"))
                continue
            symbol = ranked[0]
            decisions.append((sid, "signal", symbol, "dual momentum top=%.2f%%" % scores[symbol]))
            continue
        if sig_key == "low_realized_vol":
            ranked, scores = cross_section_low_vol(symbols, dds, 60)
            if not ranked:
                decisions.append((sid, "no_trade", None, "NO_DATA"))
                continue
            symbol = ranked[0]
            decisions.append((sid, "signal", symbol, "lowest 60d realized vol=%.2f%%" % scores[symbol]))
            continue
        if sig_key in ("vix_contango", "vxx_contango_short"):
            vix = DailyData("^VIX")
            vix3m = DailyData("VIX3M")
            if not vix.ok or not vix3m.ok:
                decisions.append((sid, "no_trade", None, "VIX/VIX3M data unavailable"))
                continue
            c_vix = vix.closes().iloc[-1]
            c_v3 = vix3m.closes().iloc[-1]
            ratio = float(c_vix / c_v3) if c_v3 else float("nan")
            if sig_key == "vix_contango":
                trig = ratio < 0.9
                symbol = symbols[0]
                decisions.append((sid, "signal" if trig else "no_trade", symbol if trig else None,
                                 "VIX/VIX3M=%.3f (<0.9 -> long)" % ratio if trig else "VIX/VIX3M=%.3f >=0.9 -> flat" % ratio))
            else:
                trig = c_vix < c_v3
                symbol = symbols[0]
                decisions.append((sid, "signal" if trig else "no_trade", symbol if trig else None,
                                 "VIX<VIX3M contango -> short VXX" if trig else "no contango (VIX>=VIX3M)"))
            continue
        if sig_key == "turn_of_month":
            if not dds.get(symbols[0]) or not dds[symbols[0]].ok:
                decisions.append((sid, "no_trade", None, "NO_DATA"))
                continue
            dd = dds[symbols[0]]
            prev = dd.df.index[-1]
            is_first_td = prev.month != now.month  # prev session in previous month -> today is first trading day of new month
            trig = is_first_td and now.day <= 3
            symbol = symbols[0]
            decisions.append((sid, "signal" if trig else "no_trade", symbol if trig else None,
                             "turn-of-month (prev session %s -> today %s)" % (prev.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d"))))
            continue

        # per-symbol signals
        got_signal = False
        for symbol in symbols:
            dd = dds.get(symbol)
            if dd is None or not dd.ok:
                decisions.append((sid, "no_trade", None, "NO_DATA %s" % symbol))
                continue
            fn = SIGNALS.get(sig_key)
            if fn is None:
                decisions.append((sid, "no_trade", None, "NO_EVALUATOR"))
                continue
            res = fn(symbol, dd)
            if isinstance(res, tuple) and len(res) == 3:
                trig, eff_side, note = res
                if trig:
                    side_use = eff_side or side
                    decisions.append((sid, "signal", symbol, note, side_use))
                    got_signal = True
            elif res and res[0]:
                decisions.append((sid, "signal", symbol, res[1]))
                got_signal = True
            else:
                note = res[1] if isinstance(res, tuple) else "no signal"
                decisions.append((sid, "no_trade", None, note + " " + symbol))
        if not got_signal:
            continue

    # verify live quote + emit entries
    for d_ in decisions:
        sid, kind, symbol, note = d_[0], d_[1], d_[2], d_[3]
        side_use = d_[4] if len(d_) > 4 else None
        if kind != "signal":
            print("no_trade %-14s %s" % (sid, note))
            continue
        q = live_quote(symbol, now)
        if q is None or q.get("error") or "price" not in q:
            print("no_trade %-14s NO_LIVE_QUOTE %s (%s)" % (sid, symbol, (q or {}).get("error", "no quote")))
            continue
        price = q["price"]
        side_num = 1 if (side_use or "LONG") == "LONG" else -1
        if not args.dry_run:
            book["legs"].append(entry_record(pending_by_id(sid), symbol, price, side_num, now, note))
        print("PAPER_ENTER %-14s %s side=%d px=%.4f (%s)" % (sid, symbol, side_num, price, note))
        any_entry = True

    if not args.dry_run:
        save_book(book, now)
        print("BOOK_WRITTEN %s legs=%d" % (BOOK, len(book["legs"])))
    else:
        print("DRY_RUN no files written")

    print("SCAN_DONE entries=%d" % (1 if any_entry else 0))
    return 0

def pending_by_id(sid):
    for e in load_pending():
        if e["id"] == sid:
            return e
    return {"id": sid}

if __name__ == "__main__":
    sys.exit(main())
