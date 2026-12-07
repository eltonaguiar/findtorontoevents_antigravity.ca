#!/usr/bin/env python3
"""TA / candlestick / screener-style battery across every asset class in the panel.

Each rule is one pre-specified signal with a fixed hold and an ATR stop; the point
is not to tune, it is to find out which of these standard constructions survives
out of sample on this data.

Honesty rails, all fixed before the run:
  - signal on bar t's close, entry at bar t+1's OPEN (never the same bar);
  - exit at the hold-bar open, or intrabar at the ATR stop if it is touched first;
  - round-trip cost per asset class from the registry's COST table;
  - IS <= 2018-12-31, OOS >= 2019-01-01, no parameter is re-fitted;
  - a survivor needs IS t >= 2 AND OOS t >= 2 AND OOS n >= 20 AND pooled n >= 40,
    and the whole battery is reported against a Bonferroni bar so the number of
    tests is visible rather than implied.

    python3 tools/ta_candle_sweep.py [--json reports/ta_sweep/results.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(ROOT, "data", "cache", "hub_scan")
OUTDIR = os.path.join(ROOT, "reports", "ta_sweep")
IS_END = pd.Timestamp("2018-12-31")

CLASS_UNIVERSE = {
    "CRYPTO": ["BTC-USD", "ETH-USD", "SOL-USD"],
    "MEMECOIN": ["DOGE-USD"],
    "EQUITY": ["AAPL", "MSFT", "NVDA"],
    "ETF": ["SPY", "QQQ", "IWM"],  # SPX dropped: index, not tradable, and colinear with SPY (cross-symbol duplicate fills)
    "BOND": ["TLT", "IEF", "SHY", "HYG", "LQD"],
    "COMMODITY": ["GC=F", "CL=F", "SI=F", "HG=F", "NG=F"],
    # The seven pairs the z-fade pre-registrations use (H-304 widened this from
    # the four majors; NZD/CAD/CHF had no panel file before 2026-12-04).
    # Nineteen pairs: the seven the z-fade pre-registrations use (H-304) plus the
    # EUR/GBP/CHF/JPY/CAD crosses and the NOK/SEK Scandies (H-305). Widening the
    # basket tests whether H-304's loss is a USD-major artefact or the rule itself.
    "FOREX": ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X",
              "NZDUSD=X", "USDCAD=X", "USDCHF=X",
              "EURCAD=X", "EURCHF=X", "EURJPY=X", "EURGBP=X", "CADCHF=X", "GBPJPY=X",
              "USDNOK=X", "USDSEK=X", "EURNOK=X", "EURSEK=X", "NZDCAD=X", "NZDJPY=X"],
}
COST = {"CRYPTO": 20, "MEMECOIN": 60, "EQUITY": 10, "ETF": 8, "BOND": 6,
        "COMMODITY": 12, "FOREX": 4}


def load(sym):
    # Resolve by history length, not by one spelling: the panel carries both
    # `EURUSD=X_1d.csv` (2003+) and `EURUSD_X_1d.csv` (2021+), and the sanitised
    # name silently gave FOREX no in-sample period at all.
    try:
        from panel_paths import clean_fx_spikes, panel_file
    except ImportError:  # imported as tools.ta_candle_sweep
        from tools.panel_paths import clean_fx_spikes, panel_file
    p = panel_file(sym)
    if not p:
        raise FileNotFoundError("no panel file for %s" % sym)
    d = pd.read_csv(p)
    d.columns = [c.strip().lower() for c in d.columns]
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d = d.dropna(subset=["date"]).set_index("date").sort_index()
    for c in ("open", "high", "low", "close", "volume"):
        d[c] = pd.to_numeric(d.get(c), errors="coerce")
    d = d.dropna(subset=["open", "high", "low", "close"])
    d = d[~d.index.duplicated(keep="last")]
    # Reversed one-day spike prints (2008 FX) must not reach a stop or an ATR.
    d, _repairs = clean_fx_spikes(d, sym)
    return d


def indicators(d):
    c, h, l, v = d["close"], d["high"], d["low"], d["volume"].fillna(0)
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    x = pd.DataFrame(index=d.index)
    x["atr"] = tr.rolling(14).mean()
    x["sma20"], x["sma50"] = c.rolling(20).mean(), c.rolling(50).mean()
    x["sma150"], x["sma200"] = c.rolling(150).mean(), c.rolling(200).mean()
    delta = c.diff()
    up = delta.clip(lower=0).rolling(14).mean()
    dn = (-delta.clip(upper=0)).rolling(14).mean()
    x["rsi14"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    u1 = delta.clip(lower=0).rolling(2).mean()
    d1 = (-delta.clip(upper=0)).rolling(2).mean()
    x["rsi2"] = 100 - 100 / (1 + u1 / d1.replace(0, np.nan))
    ema12, ema26 = c.ewm(span=12).mean(), c.ewm(span=26).mean()
    macd = ema12 - ema26
    x["macd"], x["macd_sig"] = macd, macd.ewm(span=9).mean()
    m20, s20 = c.rolling(20).mean(), c.rolling(20).std()
    x["bb_up"], x["bb_lo"] = m20 + 2 * s20, m20 - 2 * s20
    x["kc_up"], x["kc_lo"] = m20 + 2 * x["atr"], m20 - 2 * x["atr"]
    x["dc20"], x["dc55"] = h.rolling(20).max().shift(), l.rolling(20).min().shift()
    x["dc55_hi"], x["dc55_lo"] = h.rolling(55).max().shift(), l.rolling(55).min().shift()
    x["hi52"] = c.rolling(252).max()
    x["vol20"] = v.rolling(20).mean()
    o, prev_hi, prev_lo = d["open"], h.shift(), l.shift()
    body = (c - o).abs()
    upper = h - pd.concat([c, o], axis=1).max(axis=1)
    lower = pd.concat([c, o], axis=1).min(axis=1) - l
    x["bull_engulf"] = (c > o) & (c.shift() < o.shift()) & (c >= o.shift()) & (o <= c.shift())
    x["bear_engulf"] = (c < o) & (c.shift() > o.shift()) & (c <= o.shift()) & (o >= c.shift())
    x["hammer"] = (lower > 2 * body) & (upper < body) & (c > o)
    x["star"] = (upper > 2 * body) & (lower < body) & (c < o)
    x["gap_up"] = (o > prev_hi) & (c > o)
    x["gap_dn"] = (o < prev_lo) & (c > o)
    x["soldiers"] = (c > o) & (c.shift() > o.shift()) & (c.shift(2) > o.shift(2)) & \
                    (c > c.shift()) & (c.shift() > c.shift(2))
    x["crows"] = (c < o) & (c.shift() < o.shift()) & (c.shift(2) < o.shift(2)) & \
                 (c < c.shift()) & (c.shift() < c.shift(2))
    x["vol_break"] = (v > 1.5 * x["vol20"]) & (c > x["dc20"])
    # Volume-free analogue of vol_break, for classes whose panel has no volume
    # field (FOREX). Same idea - an unusually active bar closing above the
    # 20-day high - with true range standing in for volume. Pre-registered as
    # H-302 before its FOREX cell was measured.
    x["tr20"] = tr.rolling(20).mean()
    x["range_break"] = (tr > 1.5 * x["tr20"]) & (c > x["dc20"])
    x["trend_tmpl"] = (c > x["sma50"]) & (x["sma50"] > x["sma150"]) & \
                      (x["sma150"] > x["sma200"]) & (c > 0.75 * x["hi52"])
    x["vcp"] = (x["atr"] / x["atr"].rolling(60).mean().replace(0, np.nan) < 0.75) & \
               (c > x["dc20"])
    return x


def rule_specs():
    """(name, signal column or callable, direction, hold, stop_atr)."""
    L, S = 1, -1
    return [
        ("rsi2_lt10_h5", lambda d, x: x["rsi2"] < 10, L, 5, 2.0),
        ("rsi2_lt5_h3", lambda d, x: x["rsi2"] < 5, L, 3, 2.0),
        ("rsi14_lt30_above200_h10", lambda d, x: (x["rsi14"] < 30) & (d["close"] > x["sma200"]), L, 10, 2.5),
        ("macd_cross_h10", lambda d, x: (x["macd"] > x["macd_sig"]) & (x["macd"].shift() <= x["macd_sig"].shift()), L, 10, 2.5),
        ("bb_break_up_h10", lambda d, x: d["close"] > x["bb_up"], L, 10, 2.5),
        ("bb_revert_lo_h5", lambda d, x: d["close"] < x["bb_lo"], L, 5, 2.0),
        ("donchian20_h10", lambda d, x: d["close"] > x["dc20"], L, 10, 2.5),
        ("donchian55_h20", lambda d, x: d["close"] > x["dc55_hi"], L, 20, 3.0),
        ("keltner_up_h10", lambda d, x: d["close"] > x["kc_up"], L, 10, 2.5),
        ("engulf_bull_h5", lambda d, x: x["bull_engulf"], L, 5, 2.0),
        ("hammer_h5", lambda d, x: x["hammer"], L, 5, 2.0),
        ("soldiers_h5", lambda d, x: x["soldiers"], L, 5, 2.0),
        ("gap_up_h5", lambda d, x: x["gap_up"], L, 5, 2.0),
        ("gap_dn_reversal_h5", lambda d, x: x["gap_dn"], L, 5, 2.0),
        ("engulf_bear_h5", lambda d, x: x["bear_engulf"], S, 5, 2.0),
        ("star_h5", lambda d, x: x["star"], S, 5, 2.0),
        ("crows_h5", lambda d, x: x["crows"], S, 5, 2.0),
        ("vol_break_h10", lambda d, x: x["vol_break"], L, 10, 2.5),
        ("range_break_h10", lambda d, x: x["range_break"], L, 10, 2.5),
        ("trend_template_h20", lambda d, x: x["trend_tmpl"], L, 20, 3.0),
        ("vcp_break_h10", lambda d, x: x["vcp"], L, 10, 2.5),
        ("mom_12_1_h20", lambda d, x: d["close"] / d["close"].shift(252) > 1.0, L, 20, 3.0),
    ]


def backtest(d, x, sig, direction, hold, stop_mult, cost, sym, start=None):
    """Entries at the open after a signal bar; `start` = first signal-bar index that
    may open a trade (used by the forward clock so pre-registration bars cannot enter)."""
    cal = d.index
    atr = x["atr"].values
    out = []
    busy_until = -1
    s = sig(d, x).fillna(False).values
    o, lo, hi = d["open"].values, d["low"].values, d["high"].values
    for i in range(len(cal) - 1):
        if start is not None and i < start:
            continue
        if not s[i]:
            continue
        j = i + 1
        if j <= busy_until or j + hold >= len(cal):
            continue
        a = atr[i]
        if not np.isfinite(a) or a <= 0 or o[j] <= 0:
            continue
        entry, stop = o[j], o[j] - direction * stop_mult * a
        exit_i, exit_px, how = j + hold, o[j + hold], "hold"
        for k in range(j, min(j + hold, len(cal))):
            if direction > 0 and lo[k] <= stop:
                # Gap-aware fill: an open below the stop is the fill, not the stop.
                exit_i, exit_px, how = k, min(float(o[k]), stop), "stop"
                break
            if direction < 0 and hi[k] >= stop:
                # Gap-aware fill: an open above the stop is the fill, not the stop.
                exit_i, exit_px, how = k, max(float(o[k]), stop), "stop"
                break
        if exit_px <= 0:
            continue
        gross = direction * (exit_px / entry - 1.0) * 100.0
        out.append({"symbol": sym, "entry_ts": str(cal[j].date()),
                    "exit_ts": str(cal[exit_i].date()), "direction": direction,
                    "side": "LONG" if direction > 0 else "SHORT",
                    "entry_px": round(float(entry), 6), "exit_px": round(float(exit_px), 6),
                    "exit": how, "exit_reason": how, "gross_pct": round(gross, 4),
                    "net_pct": round(gross - cost / 100.0, 4)})
        busy_until = exit_i
    return out


def stats(tr):
    if len(tr) < 2:
        return {"n": len(tr)}
    v = np.array([t["net_pct"] for t in tr], float)
    sd = v.std(ddof=1)
    wins, losses = v[v > 0].sum(), abs(v[v <= 0].sum())
    is_ = [t["net_pct"] for t in tr if pd.Timestamp(t["entry_ts"]) <= IS_END]
    oos = [t["net_pct"] for t in tr if pd.Timestamp(t["entry_ts"]) > IS_END]

    def part(a):
        if len(a) < 2:
            return {"n": len(a), "mean": round(float(np.mean(a)), 3) if a else None, "t": None}
        a = np.array(a, float)
        s = a.std(ddof=1)
        return {"n": len(a), "mean": round(float(a.mean()), 3),
                "t": round(float(a.mean() / (s / np.sqrt(len(a)))), 2) if s else None}
    return {"n": len(v), "mean_net_pct": round(float(v.mean()), 3),
            "t": round(float(v.mean() / (sd / np.sqrt(len(v)))), 2) if sd else None,
            "pf": round(float(wins / losses), 2) if losses else None,
            "wr": round(float((v > 0).mean()), 3),
            "is": part(is_), "oos": part(oos)}


def _unmeasurable(name, frames):
    """Reason a (rule, class) cell produced no trades, or None if the rule can run."""
    if name != "vol_break_h10":
        return None
    if any(d["volume"].fillna(0).abs().sum() > 0 for d in frames.values()):
        return None  # volume exists; the signal simply never fired
    return "panel has no volume field for this class (vol_break needs v > 1.5x vol20)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=os.path.join(OUTDIR, "results.json"))
    ap.add_argument("--classes", default="",
                    help="comma-separated subset, e.g. FOREX (default: all)")
    a = ap.parse_args()
    os.makedirs(OUTDIR, exist_ok=True)

    want = [c.strip().upper() for c in a.classes.split(",") if c.strip()]
    universe = {c: v for c, v in CLASS_UNIVERSE.items() if not want or c in want}
    missing = [c for c in want if c not in CLASS_UNIVERSE]
    if missing:
        raise SystemExit("unknown class(es): %s (have %s)"
                         % (", ".join(missing), ", ".join(CLASS_UNIVERSE)))
    prices = {c: {s: load(s) for s in syms} for c, syms in universe.items()}
    specs = rule_specs()
    results, skipped, tests = [], [], 0
    for cls, frames in prices.items():
        for name, sig, direction, hold, stop in specs:
            trades = []
            for sym, d in frames.items():
                try:
                    x = indicators(d)
                except Exception:
                    continue
                trades += backtest(d, x, sig, direction, hold, stop, COST[cls], sym)
            if not trades:
                # Say why a cell is absent instead of dropping it: a rule that
                # needs volume cannot be measured on a class that has none, and
                # silence there reads as "no edge" when it is "no data".
                note = _unmeasurable(name, frames)
                if note:
                    skipped.append({"class": cls, "rule": name, "status": "NOT_MEASURABLE",
                                    "reason": note})
                    print("%-9s %-26s NOT_MEASURABLE  %s" % (cls, name, note))
                continue
            tests += 1
            s = stats(trades)
            s.update({"rule": name, "class": cls, "trades": trades,
                      "direction": "LONG" if direction > 0 else "SHORT",
                      "hold": hold, "stop_atr": stop, "cost_bps_rt": COST[cls]})
            s["survivor"] = bool((s.get("is") or {}).get("t", 0) and s["is"]["t"] >= 2
                                 and (s.get("oos") or {}).get("t") and s["oos"]["t"] >= 2
                                 and (s.get("oos") or {}).get("n", 0) >= 20 and s["n"] >= 40)
            results.append(s)
            print("%-9s %-26s %-5s n=%-4d mean=%6.3f t=%5.2f | IS n=%-4s t=%-5s mean=%-7s | OOS n=%-4s t=%-5s mean=%-7s %s"
                  % (cls, name, s["direction"][:5], s["n"], s["mean_net_pct"], s["t"] or 0,
                     s["is"]["n"], s["is"]["t"], s["is"]["mean"],
                     s["oos"]["n"], s["oos"]["t"], s["oos"]["mean"],
                     "SURVIVOR" if s["survivor"] else ""))

    results.sort(key=lambda r: -((r.get("oos") or {}).get("t") or -9))
    json.dump({"generated_at": pd.Timestamp.utcnow().isoformat(),
               "tests": tests, "survivors": [r for r in results if r["survivor"]],
               "not_measurable": skipped, "results": results}, open(a.json, "w"), indent=1)
    surv = [r for r in results if r["survivor"]]
    print("\n%d test(s); %d survivor(s); Bonferroni bar for %d tests at 5%% is |t| ~ %.2f"
          % (tests, len(surv), max(tests, 1),
             float(abs(np.round(-__import__("scipy.stats").stats.norm.ppf(0.025 / max(tests, 1)), 2)))))
    for r in surv:
        print("  %-9s %-26s OOS t=%s n=%s mean=%s" % (r["class"], r["rule"], r["oos"]["t"],
                                                     r["oos"]["n"], r["oos"]["mean"]))
    print("wrote", os.path.relpath(a.json, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
